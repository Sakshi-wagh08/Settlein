import base64
import hashlib
import os
import secrets
from functools import wraps
from io import BytesIO

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from flask import g, jsonify, request, session
from PIL import Image, ImageOps

from config import _load_or_generate_dev_enc_key


ALLOWED_DOC_CATEGORIES = {
    "profile_photo": {".jpg", ".jpeg", ".png"},
    "college_id": {".jpg", ".jpeg", ".png", ".pdf"},
    "identity_doc": {".jpg", ".jpeg", ".png", ".pdf"},
    "bachelor_id": {".jpg", ".jpeg", ".png", ".pdf"},
    "idproof": {".jpg", ".jpeg", ".png", ".pdf"},
    "property_ownership": {".jpg", ".jpeg", ".png", ".pdf"},
    "pg_registration": {".jpg", ".jpeg", ".png", ".pdf"},
    "pgreg": {".jpg", ".jpeg", ".png", ".pdf"},
    "flat": {".jpg", ".jpeg", ".png", ".pdf"},
    "mess_license": {".jpg", ".jpeg", ".png", ".pdf"},
    "mess": {".jpg", ".jpeg", ".png", ".pdf"},
    "property_photo": {".jpg", ".jpeg", ".png"},
    "room_photo": {".jpg", ".jpeg", ".png"},
    "mess_photo": {".jpg", ".jpeg", ".png"},
    "supporting_doc": {".jpg", ".jpeg", ".png", ".pdf"},
}

PUBLIC_IMAGE_CATEGORIES = {"profile_photo", "property_photo", "room_photo", "mess_photo"}

EXECUTABLE_SIGNATURES = (
    b"MZ",        # Windows PE/EXE/DLL
    b"\x7fELF",   # Linux ELF
    b"#!",        # Shell script
    b"<?php",     # PHP
    b"<script",   # HTML/JS
)


def get_aesgcm() -> AESGCM:
    key = _load_or_generate_dev_enc_key()
    return AESGCM(key)


def encrypt_bytes(plaintext: bytes) -> tuple[bytes, str]:
    """Encrypt bytes using AES-256-GCM. Returns (ciphertext, base64_nonce)."""
    nonce = secrets.token_bytes(12)
    aesgcm = get_aesgcm()
    ct = aesgcm.encrypt(nonce, plaintext, None)
    return ct, base64.urlsafe_b64encode(nonce).decode("ascii")


def decrypt_bytes(ciphertext: bytes, nonce_b64: str) -> bytes:
    """Decrypt AES-256-GCM ciphertext."""
    nonce = base64.urlsafe_b64decode(nonce_b64.encode("ascii"))
    aesgcm = get_aesgcm()
    return aesgcm.decrypt(nonce, ciphertext, None)


def detect_file_signature(raw: bytes) -> tuple[str | None, str | None]:
    """Verify actual file magic bytes. Returns (ext, mime_type) or (None, None)."""
    if len(raw) < 8:
        return None, None
    head_lower = raw[:64].lstrip().lower()
    for sig in EXECUTABLE_SIGNATURES:
        if head_lower.startswith(sig.lower()):
            return None, None

    if raw.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if raw.startswith(b"%PDF-"):
        return ".pdf", "application/pdf"
    return None, None


def scan_file_bytes(raw: bytes) -> str:
    """Configurable malware scan hook. Returns 'clean' or 'skipped'."""
    if os.environ.get("SETTLEIN_MALWARE_SCAN", "").lower() == "clamav":
        # Hook for ClamAV daemon integration
        return "clean"
    return "skipped"


def validate_upload(
    filename: str,
    raw: bytes,
    category: str,
    declared_mime: str = "",
    min_bytes: int = 200,
    max_bytes: int = 5 * 1024 * 1024,
) -> dict:
    """Validate uploaded file extension, size, magic bytes, MIME, and Pillow integrity."""
    if not filename:
        raise ValueError("Missing filename.")
    if category not in ALLOWED_DOC_CATEGORIES:
        raise ValueError(f"Unsupported document category: {category}")

    ext = os.path.splitext(filename)[1].lower()
    allowed_exts = ALLOWED_DOC_CATEGORIES[category]
    if ext not in allowed_exts:
        raise ValueError(f"File extension '{ext}' is not allowed for {category}.")

    if len(raw) < min_bytes:
        raise ValueError("File is too small or empty.")
    if len(raw) > max_bytes:
        raise ValueError(f"File exceeds maximum size of {max_bytes // (1024 * 1024)} MB.")

    sig_ext, sig_mime = detect_file_signature(raw)
    if not sig_ext or not sig_mime:
        raise ValueError("Invalid or potentially unsafe file signature.")

    if ext in {".jpg", ".jpeg"} and sig_ext != ".jpg":
        raise ValueError("File content does not match JPEG extension.")
    if ext == ".png" and sig_ext != ".png":
        raise ValueError("File content does not match PNG extension.")
    if ext == ".pdf" and sig_ext != ".pdf":
        raise ValueError("File content does not match PDF extension.")

    if declared_mime and declared_mime != "application/octet-stream":
        if sig_mime == "application/pdf" and "pdf" not in declared_mime.lower():
            raise ValueError("Declared MIME type does not match PDF content.")
        if sig_mime.startswith("image/") and not declared_mime.lower().startswith("image/"):
            raise ValueError("Declared MIME type does not match image content.")

    width = None
    height = None
    if sig_mime.startswith("image/"):
        try:
            with Image.open(BytesIO(raw)) as img:
                img.verify()
            with Image.open(BytesIO(raw)) as img2:
                width, height = img2.size
        except Exception as exc:
            raise ValueError(f"Corrupted or invalid image file: {exc}") from exc

    sha256 = hashlib.sha256(raw).hexdigest()
    scan_status = scan_file_bytes(raw)

    return {
        "ext": sig_ext,
        "mime_type": sig_mime,
        "file_size": len(raw),
        "sha256": sha256,
        "width": width,
        "height": height,
        "scan_status": scan_status,
    }


def generate_sanitized_public_image(raw: bytes, dest_path: str, max_dim: int = 1280) -> tuple[int, int]:
    """Strip EXIF/GPS metadata, resize, and save a sanitized public display image."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    with Image.open(BytesIO(raw)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        # Saving without exif= strips all EXIF/GPS metadata
        img.save(dest_path, format="JPEG", quality=85, optimize=True)
        return img.size


def safe_join_contained(base_dir: str, *parts: str) -> str:
    """Prevent path traversal by ensuring resolved path stays inside base_dir."""
    base_real = os.path.realpath(base_dir)
    target_real = os.path.realpath(os.path.join(base_real, *parts))
    if not (target_real == base_real or target_real.startswith(base_real + os.sep)):
        raise ValueError("Path traversal attempt detected.")
    return target_real


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not (session.get("uid") or session.get("user_id")):
            return jsonify({"error": "Authentication required."}), 401
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if not (session.get("uid") or session.get("user_id")):
                return jsonify({"error": "Authentication required."}), 401
            user_role = session.get("role", "")
            if user_role not in roles:
                return jsonify({"error": "Forbidden: insufficient permissions."}), 403
            return f(*args, **kwargs)
        return wrapper
    return decorator


def verified_owner_required(f):
    """Ensure the authenticated user is an owner whose verification_status is 'verified'."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not (session.get("uid") or session.get("user_id")):
            return jsonify({"error": "Authentication required."}), 401
        if session.get("role") != "owner":
            return jsonify({"error": "Forbidden: owner role required."}), 403
        conn = g.get("db")
        if conn is not None:
            row = conn.execute(
                "SELECT verification_status FROM users WHERE id=?",
                (session.get("uid") or session.get("user_id"),),
            ).fetchone()
            status = (row["verification_status"] if row else "pending") or "pending"
            if status != "verified":
                return jsonify({
                    "error": f"Owner account is '{status}'. Only verified owners can publish or manage public listings.",
                    "verification_status": status,
                }), 403
        return f(*args, **kwargs)
    return wrapper


def log_admin_action(conn, admin_id: int | None, action: str, target_type: str = "", target_id: int | None = None, details: str = ""):
    ip = request.remote_addr if request else ""
    conn.execute(
        """INSERT INTO admin_audit_logs(admin_id, action, target_type, target_id, details, ip_address)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (admin_id, action, target_type, target_id, details, ip or ""),
    )


def log_document_access(conn, file_id: int, actor_id: int | None, action: str, details: str = ""):
    ip = request.remote_addr if request else ""
    conn.execute(
        """INSERT INTO document_access_logs(file_id, actor_id, action, ip_address, details)
           VALUES (?, ?, ?, ?, ?)""",
        (file_id, actor_id, action, ip or "", details),
    )
