import hashlib
import os
import re
import secrets
import smtplib
import time
import uuid
from email.message import EmailMessage
from io import BytesIO

from flask import current_app, jsonify, request, session
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db import BASE_DIR, db, now_iso

DEFAULT_UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".pdf"}
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
MAX_FILE_BYTES = 5 * 1024 * 1024
MIN_FILE_BYTES = 200


def get_upload_dir():
    try:
        path = current_app.config.get("UPLOAD_DIR") or os.environ.get("SETTLEIN_UPLOAD_DIR") or DEFAULT_UPLOAD_DIR
    except RuntimeError:
        path = os.environ.get("SETTLEIN_UPLOAD_DIR") or DEFAULT_UPLOAD_DIR
    os.makedirs(path, exist_ok=True)
    return path


def otp_config():
    return {
        "expiry_seconds": int(os.environ.get("OTP_EXPIRY_SECONDS", "600")),
        "cooldown_seconds": int(os.environ.get("OTP_RESEND_COOLDOWN_SECONDS", "60")),
        "rate_limit_max": int(os.environ.get("OTP_RATE_LIMIT_MAX", "5")),
        "rate_limit_window": int(os.environ.get("OTP_RATE_LIMIT_WINDOW_SECONDS", "900")),
        "max_attempts": int(os.environ.get("OTP_MAX_ATTEMPTS", "5")),
    }


def email_valid(email: str) -> bool:
    return bool(re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$", email or ""))


def password_valid(password: str):
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long"
    if len(password) > 128:
        return False, "Password must be 128 characters or fewer"
    return True, None


def send_otp_email(to_email: str, code: str, purpose: str = "register", recipient_name: str = ""):
    """Send verification or password reset OTP email via configured SMTP server.

    Returns (sent: bool, error_message: str | None).
    """
    host = (os.environ.get("SMTP_HOST") or "").strip()
    user = (os.environ.get("SMTP_USER") or "").strip()
    pw = os.environ.get("SMTP_PASS") or ""
    port = int(os.environ.get("SMTP_PORT", "587"))
    from_addr = (os.environ.get("SMTP_FROM") or user or "").strip()
    use_ssl = (os.environ.get("SMTP_USE_SSL") or "false").strip().lower() in ("1", "true", "yes")
    use_tls = (os.environ.get("SMTP_USE_TLS") or "true").strip().lower() in ("1", "true", "yes")

    if not host or not from_addr:
        return False, "Email verification service is not configured (missing SMTP_HOST / SMTP_FROM)."

    expiry_mins = max(1, round(otp_config()["expiry_seconds"] / 60))
    greeting = f"Hello {recipient_name}," if recipient_name else "Hello,"
    if purpose == "reset":
        subject = "SettleIn Password Reset Code"
        body = (
            f"{greeting}\n\n"
            f"We received a request to reset your SettleIn password.\n"
            f"Your 6-digit verification code is: {code}\n\n"
            f"This code expires in {expiry_mins} minute(s). "
            f"If you did not request a password reset, please ignore this email.\n\n"
            f"SettleIn Security Team"
        )
    else:
        subject = "Verify Your SettleIn Email Address"
        body = (
            f"{greeting}\n\n"
            f"Thank you for registering with SettleIn.\n"
            f"Your 6-digit email verification code is: {code}\n\n"
            f"This code expires in {expiry_mins} minute(s). "
            f"Do not share this code with anyone.\n\n"
            f"SettleIn Team"
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_email
    msg.set_content(body)

    try:
        if use_ssl or port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=12) as server:
                if user and pw:
                    server.login(user, pw)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=12) as server:
                server.ehlo()
                if use_tls:
                    server.starttls()
                    server.ehlo()
                if user and pw:
                    server.login(user, pw)
                server.send_message(msg)
        return True, None
    except Exception:
        return False, "Unable to send verification email. Please check SMTP configuration and try again."


def issue_and_send_otp(conn, email: str, purpose: str, recipient_name: str = ""):
    """Enforce rate limiting, store hashed OTP, and dispatch via SMTP."""
    email = (email or "").strip().lower()
    cfg = otp_config()
    now_ts = int(time.time())
    ip_addr = request.remote_addr or ""

    # Cooldown check on most recent OTP for this email & purpose
    last_row = conn.execute(
        "SELECT sent_at, created_at FROM otp_codes WHERE email=? AND purpose=? ORDER BY id DESC LIMIT 1",
        (email, purpose),
    ).fetchone()
    if last_row and last_row["sent_at"]:
        elapsed = now_ts - int(last_row["sent_at"])
        if elapsed < cfg["cooldown_seconds"]:
            wait_s = cfg["cooldown_seconds"] - elapsed
            return False, f"Please wait {wait_s} seconds before requesting another OTP.", 429, wait_s

    # Rolling window rate limit check
    window_start = now_ts - cfg["rate_limit_window"]
    recent_count = conn.execute(
        "SELECT COUNT(*) FROM otp_codes WHERE email=? AND purpose=? AND sent_at>=?",
        (email, purpose, window_start),
    ).fetchone()[0]
    if recent_count >= cfg["rate_limit_max"]:
        return (
            False,
            "Too many OTP requests. Please wait a few minutes before trying again.",
            429,
            cfg["cooldown_seconds"],
        )

    code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = now_ts + cfg["expiry_seconds"]
    cur = conn.execute(
        """INSERT INTO otp_codes(email,purpose,code_hash,expires_at,sent_at,ip_address,attempts,verified,created_at)
           VALUES(?,?,?,?,?,?,0,0,?)""",
        (email, purpose, generate_password_hash(code), expires_at, now_ts, ip_addr, now_iso()),
    )
    otp_id = cur.lastrowid

    sent, err_msg = send_otp_email(email, code, purpose=purpose, recipient_name=recipient_name)
    if not sent:
        # Roll back the unsent OTP record so rate limit isn't polluted by config outage
        conn.execute("DELETE FROM otp_codes WHERE id=?", (otp_id,))
        conn.commit()
        return False, err_msg, 503, 0

    conn.commit()
    return True, f"Verification code sent to {email}.", 200, cfg["cooldown_seconds"]


def verify_otp_record(conn, email: str, code: str, purpose: str):
    """Verify a 6-digit OTP against the latest active record for email & purpose."""
    email = (email or "").strip().lower()
    code = (code or "").strip()
    cfg = otp_config()

    if not re.match(r"^\d{6}$", code):
        return False, "Please enter a valid 6-digit verification code"

    row = conn.execute(
        "SELECT * FROM otp_codes WHERE email=? AND purpose=? ORDER BY id DESC LIMIT 1",
        (email, purpose),
    ).fetchone()
    if not row:
        return False, "No active verification code found. Please request a new code."
    if row["verified"]:
        return False, "This verification code has already been used. Please request a new code."
    if int(time.time()) > int(row["expires_at"]):
        return False, "Verification code has expired. Please request a new code."
    if int(row["attempts"]) >= cfg["max_attempts"]:
        return False, "Too many incorrect attempts. Please request a new verification code."

    if check_password_hash(row["code_hash"], code):
        conn.execute("UPDATE otp_codes SET verified=1 WHERE id=?", (row["id"],))
        conn.commit()
        return True, "Verification successful"

    new_attempts = int(row["attempts"]) + 1
    conn.execute("UPDATE otp_codes SET attempts=? WHERE id=?", (new_attempts, row["id"]))
    conn.commit()
    remaining = max(0, cfg["max_attempts"] - new_attempts)
    if remaining == 0:
        return False, "Too many incorrect attempts. Please request a new verification code."
    return False, f"Incorrect verification code. {remaining} attempt(s) remaining."


def verify_and_store_document(file_storage, user_id: int, doc_type: str, doc_label: str):
    """Validate extension, size, magic signature, and image integrity before storing."""
    if not file_storage or not file_storage.filename:
        return None, f"{doc_label} file is missing"

    orig_name = secure_filename(file_storage.filename) or "document"
    ext = os.path.splitext(orig_name)[1].lower()
    if ext not in ALLOWED_EXTS:
        return None, f"{doc_label}: Only JPG, PNG, or PDF files are allowed"

    data = file_storage.read()
    size = len(data)
    if size < MIN_FILE_BYTES:
        return None, f"{doc_label}: File is empty or corrupted"
    if size > MAX_FILE_BYTES:
        return None, f"{doc_label}: File exceeds 5 MB limit"

    mime = "application/octet-stream"
    note = ""
    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            return None, f"{doc_label}: Invalid PDF file signature"
        mime = "application/pdf"
        note = f"Validated PDF document ({round(size / 1024, 1)} KB)"
    elif ext == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            return None, f"{doc_label}: Invalid PNG image signature"
        mime = "image/png"
    elif ext in (".jpg", ".jpeg"):
        if not data.startswith(b"\xff\xd8\xff"):
            return None, f"{doc_label}: Invalid JPEG image signature"
        mime = "image/jpeg"

    if mime.startswith("image/"):
        try:
            with Image.open(BytesIO(data)) as img:
                img.verify()
            with Image.open(BytesIO(data)) as img2:
                w, h = img2.size
            if w < 80 or h < 80:
                return None, f"{doc_label}: Image resolution too low ({w}x{h}px). Upload a clear document photo."
            note = f"Validated {ext.upper().lstrip('.')} image ({w}x{h}px, {round(size / 1024, 1)} KB)"
        except Exception:
            return None, f"{doc_label}: Image file is unreadable or damaged"

    sha256 = hashlib.sha256(data).hexdigest()
    upload_dir = get_upload_dir()
    user_dir = os.path.join(upload_dir, str(user_id))
    os.makedirs(user_dir, exist_ok=True)
    safe_type = re.sub(r"[^a-z0-9_]", "_", (doc_type or "id").lower())[:24]
    safe_name = f"{safe_type}_{uuid.uuid4().hex[:10]}{ext}"
    rel_path = os.path.join(str(user_id), safe_name)
    abs_path = os.path.join(upload_dir, rel_path)
    with open(abs_path, "wb") as fp:
        fp.write(data)

    return {
        "doc_type": doc_type,
        "doc_label": doc_label,
        "original_filename": orig_name,
        "stored_path": rel_path,
        "mime_type": mime,
        "file_size": size,
        "sha256": sha256,
        "status": "pending_review",
        "verification_note": note,
        "uploaded_at": now_iso(),
    }, None


def verify_and_store_listing_image(file_storage, owner_id: int):
    """Validate and store a listing image (JPG/PNG)."""
    if not file_storage or not file_storage.filename:
        return None, "Image file is missing"
    orig_name = secure_filename(file_storage.filename) or "listing.jpg"
    ext = os.path.splitext(orig_name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        return None, "Only JPG or PNG images are allowed for listing photos"
    data = file_storage.read()
    size = len(data)
    if size < MIN_FILE_BYTES or size > MAX_FILE_BYTES:
        return None, "Listing image must be between 200 bytes and 5 MB"
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None, "Invalid PNG image signature"
    if ext in (".jpg", ".jpeg") and not data.startswith(b"\xff\xd8\xff"):
        return None, "Invalid JPEG image signature"
    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
        with Image.open(BytesIO(data)) as img2:
            w, h = img2.size
        if w < 100 or h < 100:
            return None, "Listing image must be at least 100x100px"
    except Exception:
        return None, "Image file is unreadable or damaged"

    upload_dir = get_upload_dir()
    listing_dir = os.path.join(upload_dir, "listings", str(owner_id))
    os.makedirs(listing_dir, exist_ok=True)
    fname = f"prop_{uuid.uuid4().hex[:12]}{ext}"
    with open(os.path.join(listing_dir, fname), "wb") as fp:
        fp.write(data)
    return f"/api/listing-images/{owner_id}/{fname}", None


def is_fully_verified(u) -> bool:
    if not u:
        return False
    return (
        bool(u["email_verified"])
        and (u["document_status"] or "not_submitted") == "approved"
        and (u["account_status"] or "active") == "active"
    )


def verification_summary(u):
    doc_status = (u["document_status"] or "not_submitted") if u else "not_submitted"
    email_ver = bool(u["email_verified"]) if u else False
    return {
        "email_verified": email_ver,
        "document_submitted": doc_status in ("pending_review", "approved", "rejected"),
        "document_status": doc_status,
        "rejection_reason": (u["rejection_reason"] or "") if u else "",
        "is_fully_verified": is_fully_verified(u),
        "can_enquire": is_fully_verified(u),
    }


def require_auth(roles=None):
    """Authenticate current session user and optionally enforce allowed role(s)."""
    uid = session.get("uid")
    if not uid:
        return None, (jsonify(error="Please login first"), 401)
    u = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        session.clear()
        return None, (jsonify(error="Session expired. Please login again."), 401)
    if (u["account_status"] or "active") != "active":
        session.clear()
        return None, (jsonify(error="Your account has been suspended. Contact support."), 403)
    if roles:
        allowed = [roles] if isinstance(roles, str) else list(roles)
        user_role = (u["role"] or "user").lower()
        if user_role not in allowed:
            return None, (jsonify(error="You do not have permission to access this resource"), 403)
    return u, None


def user_payload(u, conn):
    docs = [
        {
            "id": d["id"],
            "doc_type": d["doc_type"],
            "doc_label": d["doc_label"],
            "original_filename": d["original_filename"],
            "mime_type": d["mime_type"],
            "file_size": d["file_size"],
            "status": d["status"],
            "verification_note": d["verification_note"],
            "rejection_reason": d["rejection_reason"] or "",
            "uploaded_at": d["uploaded_at"],
            "reviewed_at": d["reviewed_at"] or "",
        }
        for d in conn.execute("SELECT * FROM documents WHERE user_id=? ORDER BY id DESC", (u["id"],)).fetchall()
    ]
    doc_status = u["document_status"] or "not_submitted"
    email_ver = bool(u["email_verified"])
    return {
        "id": u["id"],
        "name": u["name"],
        "email": u["email"],
        "role": u["role"] or "user",
        "phone": u["phone"] or "",
        "age": u["age"],
        "gender": u["gender"] or "",
        "id_type": u["id_type"] or "",
        "email_verified": email_ver,
        "document_status": doc_status,
        "verification_status": u["verification_status"] or doc_status,
        "rejection_reason": u["rejection_reason"] or "",
        "doc_submitted_at": u["doc_submitted_at"] or "",
        "doc_reviewed_at": u["doc_reviewed_at"] or "",
        "account_status": u["account_status"] or "active",
        "is_fully_verified": is_fully_verified(u),
        "can_enquire": is_fully_verified(u),
        "shop_name": u["shop_name"] or "",
        "address": u["address"] or "",
        "created_at": u["created_at"] or "",
        "documents": docs,
    }
