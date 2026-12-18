from flask import Blueprint, g, jsonify, request, session

from db import now_iso
from security import log_admin_action, role_required

admin_bp = Blueprint("admin", __name__)


@admin_bp.get("/api/admin/stats")
@role_required("admin")
def admin_stats():
    conn = g.db
    total_users = conn.execute("SELECT COUNT(*) FROM users WHERE role='bachelor'").fetchone()[0]
    total_owners = conn.execute("SELECT COUNT(*) FROM users WHERE role='owner'").fetchone()[0]
    verified_owners = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role='owner' AND verification_status='verified'"
    ).fetchone()[0]
    pending_apps = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role='owner' AND verification_status IN ('pending', 'under_review')"
    ).fetchone()[0]
    rejected_apps = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role='owner' AND verification_status='rejected'"
    ).fetchone()[0]

    total_pg = conn.execute("SELECT COUNT(*) FROM listings WHERE cat='pg'").fetchone()[0]
    total_mess = conn.execute("SELECT COUNT(*) FROM listings WHERE cat='mess'").fetchone()[0]
    total_flats = conn.execute("SELECT COUNT(*) FROM listings WHERE cat='flat'").fetchone()[0]
    total_enquiries = conn.execute("SELECT COUNT(*) FROM enquiries").fetchone()[0]
    total_docs = conn.execute("SELECT COUNT(*) FROM uploaded_files").fetchone()[0]

    recent_users = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, email, role, verification_status, created_at FROM users ORDER BY id DESC LIMIT 8"
        ).fetchall()
    ]
    recent_verifications = [
        dict(r)
        for r in conn.execute(
            """SELECT vh.*, u.name AS owner_name, a.name AS admin_name
               FROM verification_history vh
               LEFT JOIN users u ON u.id = vh.owner_id
               LEFT JOIN users a ON a.id = vh.admin_id
               ORDER BY vh.id DESC LIMIT 10"""
        ).fetchall()
    ]

    return jsonify({
        "metrics": {
            "total_users": total_users,
            "total_owners": total_owners,
            "verified_owners": verified_owners,
            "pending_applications": pending_apps,
            "rejected_applications": rejected_apps,
            "total_pg_listings": total_pg,
            "total_mess_listings": total_mess,
            "total_flat_listings": total_flats,
            "total_enquiries": total_enquiries,
            "total_uploaded_documents": total_docs,
        },
        "recent_registrations": recent_users,
        "recent_verification_activities": recent_verifications,
    })


@admin_bp.get("/api/admin/owners")
@role_required("admin")
def list_owners():
    conn = g.db
    status = request.args.get("status", "").strip().lower()
    q = request.args.get("q", "").strip().lower()
    page = max(1, int(request.args.get("page", 1)))
    per_page = min(50, max(1, int(request.args.get("per_page", 20))))
    offset = (page - 1) * per_page

    where = ["u.role = 'owner'"]
    params = []
    if status:
        where.append("u.verification_status = ?")
        params.append(status)
    if q:
        where.append("(LOWER(u.name) LIKE ? OR LOWER(u.email) LIKE ? OR LOWER(u.shop_name) LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like])

    where_sql = " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM users u WHERE {where_sql}", params).fetchone()[0]
    rows = conn.execute(
        f"""SELECT u.id, u.name, u.email, u.phone, u.shop_name, u.address,
                   u.verification_status, u.otp_verified, u.created_at,
                   (SELECT COUNT(*) FROM uploaded_files uf WHERE uf.user_id = u.id) AS doc_count,
                   (SELECT COUNT(*) FROM listings l WHERE l.owner_id = u.id) AS listing_count
            FROM users u
            WHERE {where_sql}
            ORDER BY u.id DESC
            LIMIT ? OFFSET ?""",
        [*params, per_page, offset],
    ).fetchall()

    return jsonify({
        "owners": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "per_page": per_page,
    })


@admin_bp.get("/api/admin/owners/<int:owner_id>")
@role_required("admin")
def get_owner_detail(owner_id: int):
    conn = g.db
    owner = conn.execute(
        """SELECT id, name, email, phone, shop_name, address, verification_status, otp_verified, created_at
           FROM users WHERE id=? AND role='owner'""",
        (owner_id,),
    ).fetchone()
    if not owner:
        return jsonify({"error": "Owner not found."}), 404

    docs = [
        dict(r)
        for r in conn.execute(
            """SELECT id, category, original_filename, mime_type, file_size, sha256,
                      status, rejection_reason, uploaded_at
               FROM uploaded_files WHERE user_id=? ORDER BY id DESC""",
            (owner_id,),
        ).fetchall()
    ]
    history = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM verification_history WHERE owner_id=? ORDER BY id DESC",
            (owner_id,),
        ).fetchall()
    ]
    listings = [
        dict(r)
        for r in conn.execute(
            "SELECT id, cat, name, area, price, status, created_at FROM listings WHERE owner_id=? ORDER BY id DESC",
            (owner_id,),
        ).fetchall()
    ]

    return jsonify({
        "owner": dict(owner),
        "documents": docs,
        "history": history,
        "listings": listings,
    })


def _transition_owner_status(owner_id: int, new_status: str, action: str, reason: str = ""):
    conn = g.db
    admin_id = session.get("uid") or session.get("user_id")
    owner = conn.execute(
        "SELECT id, verification_status FROM users WHERE id=? AND role='owner'",
        (owner_id,),
    ).fetchone()
    if not owner:
        return None, ("Owner not found.", 404)

    prev_status = owner["verification_status"] or "pending"
    ts = now_iso()

    conn.execute(
        "UPDATE users SET verification_status=?, updated_at=? WHERE id=?",
        (new_status, ts, owner_id),
    )
    conn.execute(
        """UPDATE owner_profiles
           SET verification_status=?, verified_at=?, verified_by=?, rejection_reason=?, updated_at=?
           WHERE user_id=?""",
        (new_status, ts if new_status == "verified" else None, admin_id, reason, ts, owner_id),
    )
    conn.execute(
        """UPDATE owner_verification_applications
           SET status=?, reviewed_at=?, reviewed_by=?, admin_notes=?, rejection_reason=?
           WHERE owner_id=?""",
        (new_status, ts, admin_id, reason, reason if new_status == "rejected" else "", owner_id),
    )

    if new_status == "verified":
        conn.execute(
            "UPDATE listings SET status='active' WHERE owner_id=? AND status='pending_verification'",
            (owner_id,),
        )
        conn.execute(
            "UPDATE uploaded_files SET status='verified', reviewed_by=?, reviewed_at=? WHERE user_id=? AND status='pending_review'",
            (admin_id, ts, owner_id),
        )
    elif new_status == "suspended":
        conn.execute(
            "UPDATE listings SET status='suspended' WHERE owner_id=? AND status='active'",
            (owner_id,),
        )
    elif new_status == "rejected":
        conn.execute(
            "UPDATE uploaded_files SET status='rejected', rejection_reason=?, reviewed_by=?, reviewed_at=? WHERE user_id=? AND status IN ('pending_review', 'under_review')",
            (reason, admin_id, ts, owner_id),
        )

    conn.execute(
        """INSERT INTO verification_history(owner_id, admin_id, action, previous_status, new_status, reason_or_notes, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (owner_id, admin_id, action, prev_status, new_status, reason, ts),
    )
    conn.execute(
        "INSERT INTO notifications(user_id, kind, message, created_at) VALUES (?, 'verification', ?, ?)",
        (owner_id, f"Your owner verification status was updated to '{new_status}'. {reason}".strip(), ts),
    )
    log_admin_action(conn, admin_id, action, "owner", owner_id, f"{prev_status} -> {new_status}: {reason}")
    conn.commit()
    return {"ok": True, "owner_id": owner_id, "previous_status": prev_status, "new_status": new_status}, None


@admin_bp.post("/api/admin/owners/<int:owner_id>/verify")
@role_required("admin")
def verify_owner(owner_id: int):
    data = request.get_json(silent=True) or {}
    notes = (data.get("notes") or "Approved by administrator").strip()
    res, err = _transition_owner_status(owner_id, "verified", "approve_owner", notes)
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify(res)


@admin_bp.post("/api/admin/owners/<int:owner_id>/reject")
@role_required("admin")
def reject_owner(owner_id: int):
    data = request.get_json(silent=True) or {}
    reason = (data.get("reason") or "").strip()
    if not reason:
        return jsonify({"error": "Rejection reason is required."}), 400
    res, err = _transition_owner_status(owner_id, "rejected", "reject_owner", reason)
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify(res)


@admin_bp.post("/api/admin/owners/<int:owner_id>/request-docs")
@role_required("admin")
def request_more_docs(owner_id: int):
    data = request.get_json(silent=True) or {}
    notes = (data.get("notes") or "Please upload additional supporting documents.").strip()
    res, err = _transition_owner_status(owner_id, "under_review", "request_documents", notes)
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify(res)


@admin_bp.post("/api/admin/owners/<int:owner_id>/suspend")
@role_required("admin")
def suspend_owner(owner_id: int):
    data = request.get_json(silent=True) or {}
    if not data.get("confirm"):
        return jsonify({"error": "Explicit confirmation required to suspend an owner."}), 400
    reason = (data.get("reason") or "Suspended by administrator").strip()
    res, err = _transition_owner_status(owner_id, "suspended", "suspend_owner", reason)
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify(res)


@admin_bp.post("/api/admin/owners/<int:owner_id>/reopen")
@role_required("admin")
def reopen_owner(owner_id: int):
    data = request.get_json(silent=True) or {}
    notes = (data.get("notes") or "Application reopened for review").strip()
    res, err = _transition_owner_status(owner_id, "pending", "reopen_owner", notes)
    if err:
        return jsonify({"error": err[0]}), err[1]
    return jsonify(res)


@admin_bp.get("/api/admin/audit-logs")
@role_required("admin")
def get_audit_logs():
    rows = g.db.execute(
        """SELECT l.*, u.name AS admin_name
           FROM admin_audit_logs l
           LEFT JOIN users u ON u.id = l.admin_id
           ORDER BY l.id DESC LIMIT 100"""
    ).fetchall()
    return jsonify({"logs": [dict(r) for r in rows]})
