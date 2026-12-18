import os
import secrets
from flask import Blueprint, Response, current_app, g, jsonify, request, session

from db import now_iso
from security import (
    PUBLIC_IMAGE_CATEGORIES,
    decrypt_bytes,
    encrypt_bytes,
    generate_sanitized_public_image,
    log_document_access,
    login_required,
    safe_join_contained,
    validate_upload,
)

docs_bp = Blueprint("docs", __name__)


def _save_encrypted_file(user_id: int, category: str, file_storage) -> dict:
    raw = file_storage.read()
    meta = validate_upload(
        filename=file_storage.filename or "",
        raw=raw,
        category=category,
        declared_mime=file_storage.mimetype or "",
        min_bytes=current_app.config.get("MIN_FILE_BYTES", 200),
        max_bytes=current_app.config.get("MAX_FILE_BYTES", 5 * 1024 * 1024),
    )

    private_dir = current_app.config["PRIVATE_UPLOAD_DIR"]
    user_dir = safe_join_contained(private_dir, str(user_id))
    os.makedirs(user_dir, exist_ok=True)

    stored_filename = f"{secrets.token_hex(16)}{meta['ext']}"
    storage_path = safe_join_contained(user_dir, stored_filename)

    ciphertext, nonce_b64 = encrypt_bytes(raw)
    with open(storage_path, "wb") as f:
        f.write(ciphertext)

    is_public = 1 if category in PUBLIC_IMAGE_CATEGORIES else 0
    public_url = ""
    if is_public:
        public_dir = current_app.config["PUBLIC_MEDIA_DIR"]
        pub_name = f"{secrets.token_hex(16)}.jpg"
        pub_path = safe_join_contained(public_dir, pub_name)
        generate_sanitized_public_image(raw, pub_path)
        public_url = f"/media/listings/{pub_name}"

    return {
        "original_filename": file_storage.filename or stored_filename,
        "stored_filename": stored_filename,
        "storage_path": storage_path,
        "mime_type": meta["mime_type"],
        "file_size": meta["file_size"],
        "sha256": meta["sha256"],
        "enc_nonce": nonce_b64,
        "is_public_display": is_public,
        "public_url": public_url,
        "width": meta["width"],
        "height": meta["height"],
        "scan_status": meta["scan_status"],
    }


@docs_bp.post("/api/documents/upload")
@login_required
def upload_document():
    user_id = session.get("uid") or session.get("user_id")
    category = (request.form.get("category") or "supporting_doc").strip().lower()
    file_obj = request.files.get("file")
    if not file_obj:
        return jsonify({"error": "No file provided."}), 400

    try:
        saved = _save_encrypted_file(user_id, category, file_obj)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    conn = g.db
    cur = conn.execute(
        """INSERT INTO uploaded_files(
               user_id, category, original_filename, stored_filename, storage_path,
               mime_type, file_size, sha256, is_encrypted, enc_nonce,
               is_public_display, public_url, status, uploaded_at
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, 'pending_review', ?)""",
        (
            user_id,
            category,
            saved["original_filename"],
            saved["stored_filename"],
            saved["storage_path"],
            saved["mime_type"],
            saved["file_size"],
            saved["sha256"],
            saved["enc_nonce"],
            saved["is_public_display"],
            saved["public_url"],
            now_iso(),
        ),
    )
    file_id = cur.lastrowid
    conn.execute(
        """INSERT INTO file_metadata(file_id, width, height, exif_stripped, scan_status)
           VALUES (?, ?, ?, ?, ?)""",
        (file_id, saved["width"], saved["height"], 1 if saved["is_public_display"] else 0, saved["scan_status"]),
    )
    log_document_access(conn, file_id, user_id, "upload", f"category={category}")
    conn.commit()

    return jsonify({
        "ok": True,
        "file_id": file_id,
        "category": category,
        "status": "pending_review",
        "sha256": saved["sha256"],
        "public_url": saved["public_url"],
    }), 201


@docs_bp.get("/api/documents/my")
@login_required
def list_my_documents():
    user_id = session.get("uid") or session.get("user_id")
    rows = g.db.execute(
        """SELECT id, category, original_filename, mime_type, file_size, sha256,
                  is_public_display, public_url, status, rejection_reason, uploaded_at, reviewed_at
           FROM uploaded_files
           WHERE user_id=?
           ORDER BY id DESC""",
        (user_id,),
    ).fetchall()
    return jsonify({"documents": [dict(r) for r in rows]})


@docs_bp.get("/api/documents/<int:file_id>/file")
@login_required
def download_document(file_id: int):
    conn = g.db
    row = conn.execute("SELECT * FROM uploaded_files WHERE id=?", (file_id,)).fetchone()
    if not row:
        return jsonify({"error": "Document not found."}), 404

    user_id = session.get("uid") or session.get("user_id")
    role = session.get("role", "bachelor")
    if row["user_id"] != user_id and role != "admin":
        log_document_access(conn, file_id, user_id, "unauthorized_access_attempt")
        conn.commit()
        return jsonify({"error": "Forbidden: you do not have access to this document."}), 403

    storage_path = row["storage_path"]
    if not os.path.exists(storage_path):
        return jsonify({"error": "Stored file missing on disk."}), 404

    with open(storage_path, "rb") as f:
        data = f.read()

    if row["is_encrypted"] and row["enc_nonce"]:
        try:
            data = decrypt_bytes(data, row["enc_nonce"])
        except Exception:
            return jsonify({"error": "Failed to decrypt document."}), 500

    log_document_access(conn, file_id, user_id, "download", f"role={role}")
    conn.commit()

    return Response(
        data,
        mimetype=row["mime_type"],
        headers={
            "Content-Disposition": f'inline; filename="{row["original_filename"]}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store, private",
        },
    )


@docs_bp.post("/api/documents/<int:file_id>/replace")
@login_required
def replace_document(file_id: int):
    conn = g.db
    row = conn.execute("SELECT * FROM uploaded_files WHERE id=?", (file_id,)).fetchone()
    if not row:
        return jsonify({"error": "Document not found."}), 404
    if row["user_id"] != (session.get("uid") or session.get("user_id")):
        return jsonify({"error": "Forbidden."}), 403

    file_obj = request.files.get("file")
    if not file_obj:
        return jsonify({"error": "No replacement file provided."}), 400

    try:
        saved = _save_encrypted_file(session.get("uid") or session.get("user_id"), row["category"], file_obj)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    conn.execute(
        """UPDATE uploaded_files
           SET original_filename=?, stored_filename=?, storage_path=?, mime_type=?,
               file_size=?, sha256=?, is_encrypted=1, enc_nonce=?, is_public_display=?,
               public_url=?, status='pending_review', rejection_reason='', uploaded_at=?
           WHERE id=?""",
        (
            saved["original_filename"],
            saved["stored_filename"],
            saved["storage_path"],
            saved["mime_type"],
            saved["file_size"],
            saved["sha256"],
            saved["enc_nonce"],
            saved["is_public_display"],
            saved["public_url"],
            now_iso(),
            file_id,
        ),
    )
    log_document_access(conn, file_id, session.get("uid") or session.get("user_id"), "replace")
    conn.commit()
    return jsonify({"ok": True, "file_id": file_id, "status": "pending_review"})


@docs_bp.post("/api/documents/<int:file_id>/resubmit")
@login_required
def resubmit_document(file_id: int):
    conn = g.db
    row = conn.execute("SELECT * FROM uploaded_files WHERE id=?", (file_id,)).fetchone()
    if not row:
        return jsonify({"error": "Document not found."}), 404
    if row["user_id"] != (session.get("uid") or session.get("user_id")):
        return jsonify({"error": "Forbidden."}), 403
    if row["status"] not in ("rejected", "expired"):
        return jsonify({"error": "Only rejected or expired documents can be resubmitted."}), 400

    conn.execute(
        "UPDATE uploaded_files SET status='pending_review', rejection_reason='' WHERE id=?",
        (file_id,),
    )
    log_document_access(conn, file_id, session.get("uid") or session.get("user_id"), "resubmit")
    conn.commit()
    return jsonify({"ok": True, "file_id": file_id, "status": "pending_review"})
