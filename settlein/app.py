import os
import re

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

from auth_utils import (
    email_valid,
    get_upload_dir,
    is_fully_verified,
    issue_and_send_otp,
    otp_config,
    password_valid,
    require_auth,
    user_payload,
    verification_summary,
    verify_and_store_document,
    verify_and_store_listing_image,
    verify_otp_record,
)
from data import AREA_COORDS, BUS_ROUTES, METRO_LINES, find_best_routes
from db import BASE_DIR, close_db, db, init_db, now_iso

load_dotenv(os.path.join(BASE_DIR, ".env"))

app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = os.environ.get("SETTLEIN_SECRET", "settlein-dev-secret-2026-key")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB request cap
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

app.teardown_appcontext(close_db)


def resolve_coords(area: str, lat=None, lng=None):
    try:
        if lat not in (None, "", 0, "0") and lng not in (None, "", 0, "0"):
            return float(lat), float(lng)
    except (TypeError, ValueError):
        pass
    for key, coords in AREA_COORDS.items():
        if key.lower() == (area or "").strip().lower() or key.lower() in (area or "").lower():
            return coords
    return 18.5204, 73.8567


def notify_admins(conn, kind: str, message: str):
    admins = conn.execute("SELECT id FROM users WHERE role='admin' AND account_status='active'").fetchall()
    now = now_iso()
    for adm in admins:
        conn.execute(
            "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
            (adm["id"], kind, message, 0, now),
        )


def redirect_for_role(role: str) -> str:
    if role == "admin":
        return "admin.html"
    if role == "owner":
        return "owner.html"
    return "home.html"


# -------------------- STATIC ENTRY --------------------
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "login.html")


# -------------------- AUTHENTICATION & EMAIL VERIFICATION --------------------
@app.post("/api/auth/register")
def auth_register():
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    confirm_password = d.get("confirm_password") or ""
    raw_role = (d.get("role") or "user").strip().lower()
    role = "user" if raw_role == "bachelor" else raw_role

    if role == "admin":
        return jsonify(error="Admin accounts cannot be created through public registration."), 403
    if role not in ("user", "owner"):
        return jsonify(error="Account type must be either User or Owner."), 400
    if len(name) < 2:
        return jsonify(error="Full name must be at least 2 characters long."), 400
    if not email_valid(email):
        return jsonify(error="Please enter a valid email address."), 400
    ok_pw, pw_err = password_valid(password)
    if not ok_pw:
        return jsonify(error=pw_err), 400
    if password != confirm_password:
        return jsonify(error="Passwords do not match."), 400

    conn = db()
    existing = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    now = now_iso()
    pw_hash = generate_password_hash(password)
    created_new = False

    if existing:
        if existing["email_verified"]:
            return jsonify(error="An account with this email already exists. Please log in."), 409
        # Unverified pending registration: update details and resend OTP
        conn.execute(
            """UPDATE users
               SET name=?, password=?, role=?, updated_at=?
               WHERE id=?""",
            (name, pw_hash, role, now, existing["id"]),
        )
        user_id = existing["id"]
    else:
        cur = conn.execute(
            """INSERT INTO users(name,email,password,role,verification_status,otp_verified,email_verified,document_status,account_status,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (name, email, pw_hash, role, "not_submitted", 0, 0, "not_submitted", "active", now, now),
        )
        user_id = cur.lastrowid
        created_new = True

    conn.commit()

    sent, msg, status_code, cooldown = issue_and_send_otp(conn, email, "register", recipient_name=name)
    if not sent:
        if created_new:
            conn.execute("DELETE FROM users WHERE id=? AND email_verified=0", (user_id,))
            conn.commit()
        return jsonify(error=msg, retry_after=cooldown), status_code

    cfg = otp_config()
    return jsonify(
        ok=True,
        email=email,
        role=role,
        message=msg,
        expires_in=cfg["expiry_seconds"],
        cooldown_seconds=cooldown,
    ), 201


@app.post("/api/auth/verify-email")
def auth_verify_email():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    code = (d.get("otp_code") or d.get("code") or "").strip()

    if not email_valid(email):
        return jsonify(error="Please enter a valid email address."), 400

    conn = db()
    u = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u:
        return jsonify(error="Account not found for this email."), 404
    if u["email_verified"]:
        return jsonify(ok=True, message="Email is already verified. You can log in now.")

    ok, msg = verify_otp_record(conn, email, code, "register")
    if not ok:
        return jsonify(verified=False, error=msg), 400

    conn.execute(
        "UPDATE users SET email_verified=1, otp_verified=1, updated_at=? WHERE id=?",
        (now_iso(), u["id"]),
    )
    conn.commit()
    return jsonify(ok=True, verified=True, message="Email verified successfully! You can now log in.")


@app.post("/api/auth/resend-otp")
def auth_resend_otp():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    purpose = (d.get("purpose") or "register").strip().lower()
    if purpose not in ("register", "reset"):
        purpose = "register"
    if not email_valid(email):
        return jsonify(error="Please enter a valid email address."), 400

    conn = db()
    u = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if purpose == "register":
        if not u:
            return jsonify(error="No registration found for this email."), 404
        if u["email_verified"]:
            return jsonify(error="This email is already verified. Please log in."), 400
    else:
        if not u or (u["account_status"] or "active") != "active":
            return jsonify(ok=True, message="If an active account exists, a verification code has been sent."), 200

    sent, msg, status_code, cooldown = issue_and_send_otp(conn, email, purpose, recipient_name=u["name"])
    if not sent:
        return jsonify(error=msg, retry_after=cooldown), status_code

    cfg = otp_config()
    return jsonify(
        ok=True,
        message=msg,
        expires_in=cfg["expiry_seconds"],
        cooldown_seconds=cooldown,
    )


@app.post("/api/auth/login")
def auth_login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    wanted_role = (d.get("role") or "").strip().lower()
    if wanted_role == "bachelor":
        wanted_role = "user"

    if not email_valid(email):
        return jsonify(error="Please enter a valid email address."), 400
    if not password:
        return jsonify(error="Please enter your password."), 400

    conn = db()
    u = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u or not check_password_hash(u["password"], password):
        return jsonify(error="Invalid email or password."), 401

    if (u["account_status"] or "active") != "active":
        return jsonify(error="Your account has been suspended. Please contact an administrator."), 403

    actual_role = (u["role"] or "user").lower()
    if actual_role == "bachelor":
        actual_role = "user"

    if wanted_role and actual_role != wanted_role:
        role_label = {"user": "User", "owner": "Owner", "admin": "Admin"}.get(actual_role, actual_role.title())
        return jsonify(error=f"This account is registered as {role_label}. Please select the {role_label} role to log in."), 403

    if not u["email_verified"]:
        return (
            jsonify(
                error="Your email address is not verified yet. Please verify the OTP sent to your email before logging in.",
                code="EMAIL_NOT_VERIFIED",
                email=email,
            ),
            403,
        )

    session.clear()
    session["uid"] = u["id"]
    session["name"] = u["name"]
    session["role"] = actual_role
    return jsonify(ok=True, redirect=redirect_for_role(actual_role), user=user_payload(u, conn))


@app.post("/api/auth/forgot-password")
def auth_forgot_password():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    if not email_valid(email):
        return jsonify(error="Please enter a valid email address."), 400

    conn = db()
    u = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u or (u["account_status"] or "active") != "active":
        return jsonify(
            ok=True,
            message="If an account exists for that email, a password reset code has been sent.",
            cooldown_seconds=otp_config()["cooldown_seconds"],
        )

    sent, msg, status_code, cooldown = issue_and_send_otp(conn, email, "reset", recipient_name=u["name"])
    if not sent:
        return jsonify(error=msg, retry_after=cooldown), status_code

    return jsonify(
        ok=True,
        message=f"Password reset code sent to {email}.",
        expires_in=otp_config()["expiry_seconds"],
        cooldown_seconds=cooldown,
    )


@app.post("/api/auth/reset-password")
def auth_reset_password():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    code = (d.get("otp_code") or d.get("code") or "").strip()
    new_password = d.get("new_password") or ""
    confirm_password = d.get("confirm_password") or ""

    if not email_valid(email):
        return jsonify(error="Please enter a valid email address."), 400
    ok_pw, pw_err = password_valid(new_password)
    if not ok_pw:
        return jsonify(error=pw_err), 400
    if new_password != confirm_password:
        return jsonify(error="Passwords do not match."), 400

    conn = db()
    u = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u:
        return jsonify(error="Invalid reset request."), 400

    ok, msg = verify_otp_record(conn, email, code, "reset")
    if not ok:
        return jsonify(error=msg), 400

    conn.execute(
        """UPDATE users
           SET password=?, email_verified=1, otp_verified=1, updated_at=?
           WHERE id=?""",
        (generate_password_hash(new_password), now_iso(), u["id"]),
    )
    conn.commit()
    return jsonify(ok=True, message="Password reset successful! You can now log in with your new password.")


@app.get("/api/me")
def me():
    u, err = require_auth()
    if err:
        return err
    return jsonify(user_payload(u, db()))


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


# -------------------- PROFILE & DOCUMENT VERIFICATION --------------------
@app.get("/api/profile")
def get_profile():
    u, err = require_auth()
    if err:
        return err
    conn = db()
    notes = [
        dict(r)
        for r in conn.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 15", (u["id"],)).fetchall()
    ]
    data = user_payload(u, conn)
    data["notifications"] = notes
    return jsonify(data)


@app.put("/api/profile")
def update_profile():
    u, err = require_auth()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or u["name"]).strip()
    phone = (d.get("phone") if d.get("phone") is not None else (u["phone"] or "")).strip()
    gender = (d.get("gender") if d.get("gender") is not None else (u["gender"] or "")).strip()
    address = (d.get("address") if d.get("address") is not None else (u["address"] or "")).strip()
    shop_name = (d.get("shop_name") if d.get("shop_name") is not None else (u["shop_name"] or "")).strip()
    age = u["age"]
    if d.get("age") not in (None, ""):
        try:
            age_val = int(d.get("age"))
            if not (16 <= age_val <= 100):
                return jsonify(error="Age must be between 16 and 100."), 400
            age = age_val
        except (TypeError, ValueError):
            return jsonify(error="Please enter a valid age."), 400

    if len(name) < 2:
        return jsonify(error="Full name must be at least 2 characters."), 400

    conn = db()
    conn.execute(
        """UPDATE users
           SET name=?, phone=?, age=?, gender=?, address=?, shop_name=?, updated_at=?
           WHERE id=?""",
        (name, phone, age, gender, address, shop_name, now_iso(), u["id"]),
    )
    session["name"] = name
    conn.commit()
    updated = conn.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    return jsonify(ok=True, user=user_payload(updated, conn))


@app.post("/api/profile/documents")
def upload_verification_document():
    u, err = require_auth(roles=["user", "owner"])
    if err:
        return err

    if not u["email_verified"]:
        return jsonify(error="Please verify your email address before submitting identity documents."), 403

    current_status = u["document_status"] or "not_submitted"
    if current_status in ("pending_review", "approved"):
        return (
            jsonify(
                error=f"Your document verification is currently '{current_status.replace('_', ' ')}' and cannot be modified."
            ),
            403,
        )

    doc_type = (request.form.get("doc_type") or "").strip().lower()
    doc_label = (request.form.get("doc_label") or "").strip()
    fobj = request.files.get("file")

    allowed_types = {
        "college_id": "College / University ID",
        "aadhaar": "Aadhaar Card",
        "pan": "PAN Card",
        "driving_license": "Driving License",
        "passport": "Passport",
        "property_proof": "Property Ownership / Rental Agreement",
        "pg_registration": "PG Registration Certificate",
        "fssai_licence": "FSSAI / Mess Licence",
    }
    if doc_type not in allowed_types:
        return jsonify(error="Please select a valid document type."), 400
    if not doc_label:
        doc_label = allowed_types[doc_type]

    meta, doc_err = verify_and_store_document(fobj, u["id"], doc_type, doc_label)
    if doc_err:
        return jsonify(error=doc_err), 400

    conn = db()
    now = now_iso()
    cur = conn.execute(
        """INSERT INTO documents(user_id,doc_type,doc_label,original_filename,stored_path,mime_type,file_size,sha256,status,verification_note,uploaded_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (
            u["id"],
            meta["doc_type"],
            meta["doc_label"],
            meta["original_filename"],
            meta["stored_path"],
            meta["mime_type"],
            meta["file_size"],
            meta["sha256"],
            "pending_review",
            meta["verification_note"],
            now,
        ),
    )
    conn.execute(
        """UPDATE users
           SET id_type=?, document_status='pending_review', verification_status='pending_review',
               rejection_reason='', doc_submitted_at=?, updated_at=?
           WHERE id=?""",
        (doc_label, now, now, u["id"]),
    )
    notify_admins(conn, "verification", f"New document verification request from {u['name']} ({u['role']}).")
    conn.commit()
    updated = conn.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    meta["id"] = cur.lastrowid
    return jsonify(ok=True, message="Document uploaded and submitted for administrator review.", document=meta, user=user_payload(updated, conn)), 201


@app.get("/api/documents/<int:doc_id>/file")
def view_document(doc_id):
    u, err = require_auth()
    if err:
        return err
    conn = db()
    if (u["role"] or "user") == "admin":
        doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    else:
        doc = conn.execute("SELECT * FROM documents WHERE id=? AND user_id=?", (doc_id, u["id"])).fetchone()
    if not doc:
        return jsonify(error="Document not found or access denied."), 404
    upload_dir = get_upload_dir()
    abs_path = os.path.abspath(os.path.join(upload_dir, doc["stored_path"]))
    if not abs_path.startswith(os.path.abspath(upload_dir)):
        return jsonify(error="Invalid document path."), 403
    if not os.path.isfile(abs_path):
        return jsonify(error="File missing on server."), 404
    return send_from_directory(os.path.dirname(abs_path), os.path.basename(abs_path), mimetype=doc["mime_type"])


@app.get("/api/listing-images/<int:owner_id>/<path:filename>")
def serve_listing_image(owner_id, filename):
    upload_dir = get_upload_dir()
    target_dir = os.path.abspath(os.path.join(upload_dir, "listings", str(owner_id)))
    if not os.path.isdir(target_dir):
        return jsonify(error="Image not found"), 404
    return send_from_directory(target_dir, filename)


# -------------------- LISTINGS, SAVED, ENQUIRIES, REVIEWS, REPORTS --------------------
@app.get("/api/listings")
def listings():
    conn = db()
    cat = (request.args.get("cat") or "").strip().lower()
    q = (request.args.get("q") or "").strip()
    area = (request.args.get("area") or "").strip()
    max_price = request.args.get("max_price")
    tag = (request.args.get("tag") or "").strip()
    sort_by = (request.args.get("sort") or "rating").strip().lower()

    sql = """
        SELECT l.*,
               COALESCE(u.name, 'SettleIn Guide') AS owner_name,
               CASE WHEN u.id IS NOT NULL AND u.document_status='approved' THEN 1 ELSE 0 END AS owner_verified,
               (SELECT COUNT(*) FROM reviews r WHERE r.listing_id = l.id) AS review_count
        FROM listings l
        LEFT JOIN users u ON u.id = l.owner_id
        WHERE COALESCE(l.status, 'active') != 'hidden'
          AND COALESCE(l.moderation_status, 'approved') != 'removed'
          AND (u.id IS NULL OR COALESCE(u.account_status, 'active') = 'active')
    """
    args = []
    if cat and cat != "all":
        sql += " AND l.cat=?"
        args.append(cat)
    if q:
        like = f"%{q}%"
        sql += " AND (l.name LIKE ? OR l.area LIKE ? OR l.info LIKE ? OR l.amenities LIKE ? OR l.address LIKE ?)"
        args.extend([like, like, like, like, like])
    if area:
        sql += " AND LOWER(l.area)=LOWER(?)"
        args.append(area)
    if max_price:
        try:
            mp = int(max_price)
            if mp > 0:
                sql += " AND l.price<=?"
                args.append(mp)
        except ValueError:
            pass
    if tag:
        tlike = f"%{tag}%"
        sql += " AND (l.info LIKE ? OR l.amenities LIKE ? OR l.sharing_type LIKE ?)"
        args.extend([tlike, tlike, tlike])

    if sort_by == "price_asc":
        sql += " ORDER BY CASE WHEN l.price=0 THEN 999999 ELSE l.price END ASC, l.rating DESC"
    elif sort_by == "price_desc":
        sql += " ORDER BY l.price DESC, l.rating DESC"
    elif sort_by == "popular":
        sql += " ORDER BY COALESCE(l.views, 0) DESC, l.rating DESC"
    else:
        sql += " ORDER BY l.rating DESC, l.id DESC"

    rows = [dict(r) for r in conn.execute(sql, args).fetchall()]

    uid = session.get("uid")
    saved_ids = set()
    if uid:
        saved_ids = {r[0] for r in conn.execute("SELECT listing_id FROM saved WHERE user_id=?", (uid,)).fetchall()}
    for r in rows:
        r["is_saved"] = r["id"] in saved_ids
    return jsonify(rows)


@app.get("/api/listings/<int:listing_id>")
def listing_detail(listing_id):
    conn = db()
    row = conn.execute(
        """SELECT l.*,
                  COALESCE(u.name, 'SettleIn Guide') AS owner_name,
                  COALESCE(u.phone, l.phone) AS contact_phone,
                  CASE WHEN u.id IS NOT NULL AND u.document_status='approved' THEN 1 ELSE 0 END AS owner_verified
           FROM listings l
           LEFT JOIN users u ON u.id=l.owner_id
           WHERE l.id=? AND COALESCE(l.moderation_status, 'approved') != 'removed'""",
        (listing_id,),
    ).fetchone()
    if not row:
        return jsonify(error="Listing not found"), 404
    conn.execute("UPDATE listings SET views = COALESCE(views, 0) + 1 WHERE id=?", (listing_id,))
    conn.commit()
    revs = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM reviews WHERE listing_id=? ORDER BY id DESC", (listing_id,)
        ).fetchall()
    ]
    data = dict(row)
    data["views"] = (data.get("views") or 0) + 1
    data["reviews"] = revs
    return jsonify(data)


@app.post("/api/save/<int:listing_id>")
def toggle_save(listing_id):
    u, err = require_auth()
    if err:
        return err
    conn = db()
    deleted = conn.execute("DELETE FROM saved WHERE user_id=? AND listing_id=?", (u["id"], listing_id)).rowcount
    if deleted == 0:
        conn.execute("INSERT OR IGNORE INTO saved(user_id, listing_id) VALUES(?,?)", (u["id"], listing_id))
        saved_state = True
    else:
        saved_state = False
    conn.commit()
    return jsonify(ok=True, saved=saved_state)


@app.get("/api/saved")
def get_saved():
    u, err = require_auth()
    if err:
        return err
    rows = db().execute(
        """SELECT l.*, 1 AS is_saved,
                  COALESCE(u.name, 'SettleIn Guide') AS owner_name,
                  CASE WHEN u.id IS NOT NULL AND u.document_status='approved' THEN 1 ELSE 0 END AS owner_verified,
                  (SELECT COUNT(*) FROM reviews r WHERE r.listing_id = l.id) AS review_count
           FROM listings l
           JOIN saved s ON s.listing_id=l.id
           LEFT JOIN users u ON u.id=l.owner_id
           WHERE s.user_id=? AND COALESCE(l.moderation_status, 'approved') != 'removed'
           ORDER BY l.rating DESC""",
        (u["id"],),
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.post("/api/enquiries")
def create_enquiry():
    u, err = require_auth()
    if err:
        return err

    if not is_fully_verified(u):
        return (
            jsonify(
                error=(
                    "Complete your email and document verification to directly enquire with PG and mess owners. "
                    "You can continue browsing listings and exploring routes in the meantime."
                ),
                code="VERIFICATION_REQUIRED",
                verification=verification_summary(u),
            ),
            403,
        )

    d = request.get_json(silent=True) or {}
    try:
        listing_id = int(d.get("listing_id") or 0)
    except (TypeError, ValueError):
        listing_id = 0
    message = (d.get("message") or "").strip()
    phone = (d.get("phone") or u["phone"] or "").strip()
    move_in = (d.get("move_in_date") or "").strip()

    if not listing_id or len(message) < 4:
        return jsonify(error="Please enter your enquiry message (at least 4 characters)."), 400

    conn = db()
    listing = conn.execute(
        "SELECT * FROM listings WHERE id=? AND COALESCE(status,'active')!='hidden' AND COALESCE(moderation_status,'approved')!='removed'",
        (listing_id,),
    ).fetchone()
    if not listing:
        return jsonify(error="Property or service listing not found."), 404

    if listing["owner_id"] and listing["owner_id"] == u["id"]:
        return jsonify(error="You cannot send an enquiry to your own listing."), 400

    now = now_iso()
    conn.execute(
        """INSERT INTO enquiries(listing_id,owner_id,bachelor_id,bachelor_name,bachelor_email,bachelor_phone,message,move_in_date,status,created_at)
           VALUES(?,?,?,?,?,?,?,?,'Pending',?)""",
        (listing_id, listing["owner_id"], u["id"], u["name"], u["email"], phone, message, move_in, now),
    )
    if listing["owner_id"]:
        conn.execute(
            "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
            (listing["owner_id"], "enquiry", f"New verified enquiry from {u['name']} for {listing['name']}", 0, now),
        )
    conn.commit()
    return jsonify(ok=True, message=f"Enquiry sent to {listing['name']}!"), 201


@app.get("/api/my-enquiries")
def my_enquiries():
    u, err = require_auth()
    if err:
        return err
    rows = db().execute(
        """SELECT e.*, l.name AS listing_name, l.area AS listing_area, l.cat AS listing_cat
           FROM enquiries e JOIN listings l ON l.id=e.listing_id
           WHERE e.bachelor_id=? ORDER BY e.id DESC""",
        (u["id"],),
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.post("/api/listings/<int:listing_id>/reviews")
def add_review(listing_id):
    u, err = require_auth()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    try:
        rating = int(d.get("rating") or 0)
    except (TypeError, ValueError):
        rating = 0
    comment = (d.get("comment") or "").strip()
    if not (1 <= rating <= 5) or len(comment) < 3:
        return jsonify(error="Select 1-5 stars and write a short review."), 400

    conn = db()
    listing = conn.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
    if not listing:
        return jsonify(error="Listing not found."), 404

    now = now_iso()
    conn.execute(
        "INSERT INTO reviews(listing_id,user_id,user_name,rating,comment,created_at) VALUES(?,?,?,?,?,?)",
        (listing_id, u["id"], u["name"], rating, comment, now),
    )
    avg_row = conn.execute("SELECT AVG(rating) AS avg_r FROM reviews WHERE listing_id=?", (listing_id,)).fetchone()
    if avg_row and avg_row["avg_r"]:
        new_avg = round((float(listing["rating"] or 4.0) + float(avg_row["avg_r"])) / 2, 1)
        conn.execute("UPDATE listings SET rating=? WHERE id=?", (min(5.0, new_avg), listing_id))
    if listing["owner_id"]:
        conn.execute(
            "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
            (listing["owner_id"], "review", f"New {rating}-star review from {u['name']} on {listing['name']}", 0, now),
        )
    conn.commit()
    return jsonify(ok=True)


@app.post("/api/listings/<int:listing_id>/report")
def report_listing(listing_id):
    u, err = require_auth()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    reason = (d.get("reason") or "").strip()
    details = (d.get("details") or "").strip()
    if len(reason) < 3:
        return jsonify(error="Please select or enter a report reason."), 400

    conn = db()
    listing = conn.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
    if not listing:
        return jsonify(error="Listing not found."), 404

    now = now_iso()
    conn.execute(
        """INSERT INTO reports(listing_id,reported_user_id,reporter_id,reason,details,status,created_at)
           VALUES(?,?,?,?,?,'open',?)""",
        (listing_id, listing["owner_id"], u["id"], reason, details, now),
    )
    notify_admins(conn, "report", f"Listing '{listing['name']}' reported for: {reason}")
    conn.commit()
    return jsonify(ok=True, message="Report submitted. Our moderation team will review it."), 201


# -------------------- PUNE METRO & BUS TRANSIT --------------------
@app.get("/api/transit/network")
def transit_network():
    return jsonify(
        areas=sorted(AREA_COORDS.keys()),
        area_coords=AREA_COORDS,
        metro_lines=METRO_LINES,
        bus_routes=BUS_ROUTES,
    )


@app.get("/api/transit/routes")
def transit_routes():
    origin = request.args.get("from", "")
    destination = request.args.get("to", "")
    mode = request.args.get("mode", "all")
    return jsonify(find_best_routes(origin, destination, mode))


# -------------------- CHATBOT --------------------
CATS = {
    "pg": ["pg", "flat", "room", "stay", "hostel", "rent", "apartment", "accommodation"],
    "mess": ["mess", "food", "tiffin", "meal", "eat", "lunch", "dinner", "thali", "dabba"],
    "travel": ["bus", "metro", "travel", "train", "transport", "station", "route", "pmpml"],
    "essentials": ["grocery", "groceries", "medical", "pharmacy", "stationery", "essential", "electronics"],
    "places": ["place", "visit", "cafe", "park", "hospital", "mall", "explore", "fort"],
    "services": ["repair", "service", "rental", "photography", "laundry", "bike"],
}
AREAS = list(AREA_COORDS.keys())
TAGS = ["boys", "girls", "veg", "non-veg", "wifi", "ac", "coep", "symbiosis", "fergusson", "sppu", "mit", "bharati", "tiffin", "flat", "1bhk"]


@app.post("/api/chat")
def chat():
    raw = (request.get_json(silent=True) or {}).get("message", "").strip()
    m = raw.lower()
    if not m:
        return jsonify(reply="Ask me anything about PGs, mess, Metro/Bus routes, or essentials in Pune!", items=[], routes=[])

    if any(g in m for g in ["hello", "hi", "hey", "help", "what can you do"]) and len(m.split()) <= 5:
        return jsonify(
            reply=(
                "Hi! I'm SettleIn Assistant. I can help you:<br>"
                "- Find PGs/Flats: <i>'girls PG in Kothrud under 7000'</i><br>"
                "- Find Mess/Tiffin: <i>'veg mess in Katraj under 3000'</i><br>"
                "- Plan Metro & Bus routes: <i>'route from Kothrud to Viman Nagar'</i><br>"
                "- Locate Hospitals, Pharmacies, Laundries & Rentals."
            ),
            items=[],
            routes=[],
        )

    mentioned_areas = []
    for a in sorted(AREAS, key=len, reverse=True):
        idx = m.find(a.lower())
        if idx != -1:
            mentioned_areas.append((idx, a))
    mentioned_areas.sort(key=lambda x: x[0])
    ordered_areas = []
    for _, a in mentioned_areas:
        if a not in ordered_areas:
            ordered_areas.append(a)

    transit_words = ["route", "go from", "reach", "to ", "metro", "bus", "how to go", "travel from", "commute"]
    if len(ordered_areas) >= 2 and any(w in m for w in transit_words):
        res = find_best_routes(ordered_areas[0], ordered_areas[1], "all")
        top_routes = res["routes"][:3]
        lines = [f"<b>Best transit from {ordered_areas[0]} to {ordered_areas[1]}:</b>"]
        for r in top_routes:
            lines.append(f"- <b>{r['mode']}</b> ({r['duration_min']} mins, {r['fare']}): {r['steps'][0]}")
        return jsonify(reply="<br>".join(lines), items=[], routes=top_routes)

    cat = next((c for c, kws in CATS.items() if any(w in m for w in kws)), None)
    area = ordered_areas[0] if ordered_areas else None
    nums = [int(n) for n in re.findall(r"\d{3,6}", m.replace(",", ""))]

    sql = "SELECT * FROM listings WHERE COALESCE(status,'active')!='hidden' AND COALESCE(moderation_status,'approved')!='removed'"
    args = []
    if cat:
        sql += " AND cat=?"
        args.append(cat)
    if area:
        sql += " AND LOWER(area)=LOWER(?)"
        args.append(area)
    if nums and cat in ("pg", "mess", None):
        sql += " AND price<=?"
        args.append(nums[0])
    for t in TAGS:
        if re.search(r"\b" + re.escape(t) + r"\b", m):
            sql += " AND (LOWER(info) LIKE ? OR LOWER(amenities) LIKE ?)"
            args.extend([f"%{t}%", f"%{t}%"])

    if "cheap" in m or "affordable" in m or "budget" in m:
        order = " ORDER BY CASE WHEN price=0 THEN 999999 ELSE price END ASC, rating DESC LIMIT 5"
    else:
        order = " ORDER BY rating DESC LIMIT 5"

    if not (cat or area or nums or any(t in m for t in TAGS) or "cheap" in m or "affordable" in m):
        words = [w for w in re.findall(r"[a-z]{3,}", m) if w not in ("find", "best", "near", "pune", "show", "want", "need")]
        if words:
            kw = f"%{words[0]}%"
            rows = [
                dict(r)
                for r in db()
                .execute(
                    sql + " AND (LOWER(name) LIKE ? OR LOWER(info) LIKE ? OR LOWER(area) LIKE ?) ORDER BY rating DESC LIMIT 5",
                    args + [kw, kw, kw],
                )
                .fetchall()
            ]
            if rows:
                return jsonify(reply=f"Here are {len(rows)} matching results:", items=rows, routes=[])
        return jsonify(
            reply="Try asking like: <i>'girls PG in Kothrud under 7000'</i>, <i>'cheapest mess in Katraj'</i>, or <i>'route from Kothrud to Swargate'</i>.",
            items=[],
            routes=[],
        )

    rows = [dict(r) for r in db().execute(sql + order, args).fetchall()]
    if not rows:
        return jsonify(reply="No exact match found. Try increasing your budget or checking nearby areas like Kothrud, Katraj, Shivajinagar, or Baner.", items=[], routes=[])

    return jsonify(reply=f"Found {len(rows)} great option(s) in Pune:", items=rows, routes=[])


# -------------------- OWNER DASHBOARD APIs --------------------
@app.get("/api/owner/dashboard")
def owner_dashboard():
    u, err = require_auth(roles="owner")
    if err:
        return err
    conn = db()
    oid = u["id"]

    props = [
        dict(r)
        for r in conn.execute(
            """SELECT l.*,
                      (SELECT COUNT(*) FROM saved s WHERE s.listing_id=l.id) AS fav_count,
                      (SELECT COUNT(*) FROM enquiries e
                       JOIN users bu ON bu.id=e.bachelor_id
                       WHERE e.listing_id=l.id AND bu.email_verified=1 AND bu.document_status='approved') AS enq_count,
                      (SELECT COUNT(*) FROM reviews r WHERE r.listing_id=l.id) AS rev_count
               FROM listings l WHERE l.owner_id=? ORDER BY l.id DESC""",
            (oid,),
        ).fetchall()
    ]

    enqs = [
        dict(r)
        for r in conn.execute(
            """SELECT e.*,
                      l.name AS property_name, l.cat AS property_cat, l.area AS property_area,
                      bu.email_verified AS sender_email_verified,
                      bu.document_status AS sender_document_status
               FROM enquiries e
               JOIN listings l ON l.id=e.listing_id
               JOIN users bu ON bu.id=e.bachelor_id
               WHERE (l.owner_id=? OR e.owner_id=?)
                 AND bu.email_verified=1
                 AND bu.document_status='approved'
                 AND COALESCE(bu.account_status, 'active')='active'
               ORDER BY e.id DESC""",
            (oid, oid),
        ).fetchall()
    ]

    revs = [
        dict(r)
        for r in conn.execute(
            """SELECT r.*, l.name AS property_name
               FROM reviews r JOIN listings l ON l.id=r.listing_id
               WHERE l.owner_id=? ORDER BY r.id DESC""",
            (oid,),
        ).fetchall()
    ]

    notes = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 20", (oid,)
        ).fetchall()
    ]

    total_views = sum(p.get("views") or 0 for p in props)
    total_favs = sum(p.get("fav_count") or 0 for p in props)
    total_reviews = len(revs)
    avg_rating = (
        round(sum(r["rating"] for r in revs) / total_reviews, 1)
        if total_reviews
        else (round(sum(p.get("rating") or 4.5 for p in props) / len(props), 1) if props else 0)
    )

    star_dist = {str(s): 0 for s in range(1, 6)}
    for r in revs:
        star_dist[str(max(1, min(5, int(r["rating"]))))] += 1

    return jsonify(
        owner=user_payload(u, conn),
        stats={
            "total_properties": len(props),
            "total_views": total_views,
            "total_favorites": total_favs,
            "total_reviews": total_reviews,
            "avg_rating": avg_rating,
            "pending_enquiries": sum(1 for e in enqs if e["status"] == "Pending"),
            "unread_notifications": sum(1 for n in notes if not n["is_read"]),
            "star_dist": star_dist,
        },
        properties=props,
        enquiries=enqs,
        reviews=revs,
        notifications=notes,
    )


@app.post("/api/owner/properties")
def owner_add_property():
    u, err = require_auth(roles="owner")
    if err:
        return err

    if request.content_type and "multipart/form-data" in request.content_type:
        d = request.form
        image_file = request.files.get("image")
    else:
        d = request.get_json(silent=True) or {}
        image_file = None

    cat = (d.get("cat") or "pg").strip().lower()
    if cat not in ("pg", "mess", "travel", "essentials", "places", "services"):
        cat = "pg"
    name = (d.get("name") or "").strip()
    area = (d.get("area") or "").strip()
    address = (d.get("address") or "").strip()
    info = (d.get("info") or "").strip()
    amenities = (d.get("amenities") or "").strip()
    sharing_type = (d.get("sharing_type") or "").strip()
    timings = (d.get("timings") or "").strip()
    phone = (d.get("phone") or u["phone"] or "").strip()
    unit = (d.get("unit") or "month").strip()
    status = (d.get("status") or "active").strip().lower()
    if status not in ("active", "full", "hidden"):
        status = "active"
    try:
        price = max(0, int(d.get("price") or 0))
    except (TypeError, ValueError):
        price = 0

    if len(name) < 2 or not area:
        return jsonify(error="Property or service name and Pune area are required."), 400

    image_url = (d.get("image_url") or "").strip()
    if image_file and image_file.filename:
        stored_url, img_err = verify_and_store_listing_image(image_file, u["id"])
        if img_err:
            return jsonify(error=img_err), 400
        image_url = stored_url

    lat, lng = resolve_coords(area, d.get("lat"), d.get("lng"))
    full_info = info or f"{name} in {area}"
    if sharing_type and sharing_type.lower() not in full_info.lower():
        full_info = f"{sharing_type}, {full_info}"
    if amenities and amenities.lower() not in full_info.lower():
        full_info = f"{full_info} | {amenities}"

    conn = db()
    now = now_iso()
    cur = conn.execute(
        """INSERT INTO listings(cat,name,area,price,unit,rating,info,lat,lng,owner_id,address,phone,amenities,sharing_type,timings,image_url,status,moderation_status,views,created_at,updated_at)
           VALUES(?,?,?,?,?,4.5,?,?,?,?,?,?,?,?,?,?,?,'approved',1,?,?)""",
        (cat, name, area, price, unit, full_info, lat, lng, u["id"], address, phone, amenities, sharing_type, timings, image_url, status, now, now),
    )
    conn.execute(
        "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
        (u["id"], "approval", f"Listing '{name}' ({cat.upper()}) is now live for users!", 0, now),
    )
    conn.commit()
    return jsonify(ok=True, id=cur.lastrowid, image_url=image_url), 201


@app.put("/api/owner/properties/<int:prop_id>")
def owner_update_property(prop_id):
    u, err = require_auth(roles="owner")
    if err:
        return err

    conn = db()
    prop = conn.execute("SELECT * FROM listings WHERE id=? AND owner_id=?", (prop_id, u["id"])).fetchone()
    if not prop:
        return jsonify(error="Property not found or access denied."), 404

    if request.content_type and "multipart/form-data" in request.content_type:
        d = request.form
        image_file = request.files.get("image")
    else:
        d = request.get_json(silent=True) or {}
        image_file = None

    name = (d.get("name") or prop["name"]).strip()
    area = (d.get("area") or prop["area"]).strip()
    cat = (d.get("cat") or prop["cat"]).strip().lower()
    address = (d.get("address") if d.get("address") is not None else prop["address"]).strip()
    phone = (d.get("phone") if d.get("phone") is not None else (prop["phone"] or "")).strip()
    unit = (d.get("unit") or prop["unit"] or "month").strip()
    info = (d.get("info") if d.get("info") is not None else prop["info"]).strip()
    amenities = (d.get("amenities") if d.get("amenities") is not None else prop["amenities"]).strip()
    sharing_type = (d.get("sharing_type") if d.get("sharing_type") is not None else prop["sharing_type"]).strip()
    timings = (d.get("timings") if d.get("timings") is not None else prop["timings"]).strip()
    status = (d.get("status") or prop["status"] or "active").strip().lower()
    if status not in ("active", "full", "hidden"):
        status = prop["status"] or "active"
    try:
        price = max(0, int(d["price"])) if "price" in d and d["price"] != "" else prop["price"]
    except (TypeError, ValueError):
        price = prop["price"]
    lat, lng = resolve_coords(area, d.get("lat") or prop["lat"], d.get("lng") or prop["lng"])

    image_url = prop["image_url"] or ""
    if "image_url" in d and d.get("image_url") is not None:
        image_url = (d.get("image_url") or "").strip()
    if image_file and image_file.filename:
        stored_url, img_err = verify_and_store_listing_image(image_file, u["id"])
        if img_err:
            return jsonify(error=img_err), 400
        image_url = stored_url

    conn.execute(
        """UPDATE listings
           SET cat=?,name=?,area=?,price=?,unit=?,phone=?,info=?,lat=?,lng=?,address=?,amenities=?,sharing_type=?,timings=?,image_url=?,status=?,updated_at=?
           WHERE id=? AND owner_id=?""",
        (cat, name, area, price, unit, phone, info, lat, lng, address, amenities, sharing_type, timings, image_url, status, now_iso(), prop_id, u["id"]),
    )
    conn.commit()
    return jsonify(ok=True, image_url=image_url)


@app.post("/api/owner/properties/<int:prop_id>/image")
def owner_upload_property_image(prop_id):
    u, err = require_auth(roles="owner")
    if err:
        return err
    conn = db()
    prop = conn.execute("SELECT * FROM listings WHERE id=? AND owner_id=?", (prop_id, u["id"])).fetchone()
    if not prop:
        return jsonify(error="Property not found or access denied."), 404
    fobj = request.files.get("image")
    stored_url, img_err = verify_and_store_listing_image(fobj, u["id"])
    if img_err:
        return jsonify(error=img_err), 400
    conn.execute("UPDATE listings SET image_url=?, updated_at=? WHERE id=? AND owner_id=?", (stored_url, now_iso(), prop_id, u["id"]))
    conn.commit()
    return jsonify(ok=True, image_url=stored_url)


@app.delete("/api/owner/properties/<int:prop_id>")
def owner_delete_property(prop_id):
    u, err = require_auth(roles="owner")
    if err:
        return err
    conn = db()
    deleted = conn.execute("DELETE FROM listings WHERE id=? AND owner_id=?", (prop_id, u["id"])).rowcount
    if not deleted:
        return jsonify(error="Property not found or access denied."), 404
    conn.commit()
    return jsonify(ok=True)


@app.post("/api/owner/enquiries/<int:enq_id>/reply")
def owner_reply_enquiry(enq_id):
    u, err = require_auth(roles="owner")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    reply_text = (d.get("reply") or "").strip()
    status = (d.get("status") or "Replied").strip()
    if not reply_text:
        return jsonify(error="Please enter a reply message."), 400

    conn = db()
    enq = conn.execute(
        """SELECT e.* FROM enquiries e JOIN listings l ON l.id=e.listing_id
           WHERE e.id=? AND (l.owner_id=? OR e.owner_id=?)""",
        (enq_id, u["id"], u["id"]),
    ).fetchone()
    if not enq:
        return jsonify(error="Enquiry not found or access denied."), 404

    conn.execute(
        "UPDATE enquiries SET owner_reply=?, status=?, replied_at=? WHERE id=?",
        (reply_text, status, now_iso(), enq_id),
    )
    if enq["bachelor_id"]:
        conn.execute(
            "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
            (enq["bachelor_id"], "enquiry", f"Owner replied to your enquiry: {reply_text[:80]}", 0, now_iso()),
        )
    conn.commit()
    return jsonify(ok=True)


@app.post("/api/owner/notifications/read")
def owner_read_notifications():
    u, err = require_auth(roles="owner")
    if err:
        return err
    conn = db()
    conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (u["id"],))
    conn.commit()
    return jsonify(ok=True)


@app.put("/api/owner/profile")
def owner_update_profile():
    u, err = require_auth(roles="owner")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or u["name"]).strip()
    phone = (d.get("phone") if d.get("phone") is not None else u["phone"]).strip()
    shop_name = (d.get("shop_name") if d.get("shop_name") is not None else u["shop_name"]).strip()
    address = (d.get("address") if d.get("address") is not None else u["address"]).strip()
    if len(name) < 2:
        return jsonify(error="Name must be at least 2 characters."), 400
    conn = db()
    conn.execute(
        "UPDATE users SET name=?, phone=?, shop_name=?, address=?, updated_at=? WHERE id=?",
        (name, phone, shop_name, address, now_iso(), u["id"]),
    )
    session["name"] = name
    conn.commit()
    return jsonify(ok=True)


# -------------------- ADMIN DASHBOARD APIs --------------------
@app.get("/api/admin/dashboard")
def admin_dashboard():
    u, err = require_auth(roles="admin")
    if err:
        return err
    conn = db()
    stats = {
        "total_users": conn.execute("SELECT COUNT(*) FROM users WHERE role='user'").fetchone()[0],
        "total_owners": conn.execute("SELECT COUNT(*) FROM users WHERE role='owner'").fetchone()[0],
        "pending_verifications": conn.execute("SELECT COUNT(*) FROM users WHERE document_status='pending_review'").fetchone()[0],
        "approved_users": conn.execute("SELECT COUNT(*) FROM users WHERE document_status='approved' AND role IN ('user','owner')").fetchone()[0],
        "total_listings": conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0],
        "active_listings": conn.execute("SELECT COUNT(*) FROM listings WHERE COALESCE(status,'active')='active' AND COALESCE(moderation_status,'approved')='approved'").fetchone()[0],
        "open_reports": conn.execute("SELECT COUNT(*) FROM reports WHERE status='open'").fetchone()[0],
        "total_enquiries": conn.execute("SELECT COUNT(*) FROM enquiries").fetchone()[0],
    }
    notes = [
        dict(r)
        for r in conn.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 15", (u["id"],)).fetchall()
    ]
    return jsonify(admin=user_payload(u, conn), stats=stats, notifications=notes)


@app.get("/api/admin/users")
def admin_list_users():
    _, err = require_auth(roles="admin")
    if err:
        return err
    conn = db()
    role_filter = (request.args.get("role") or "").strip().lower()
    doc_filter = (request.args.get("document_status") or "").strip().lower()
    acc_filter = (request.args.get("account_status") or "").strip().lower()
    q = (request.args.get("q") or "").strip()

    sql = """
        SELECT id, name, email, role, phone, age, gender, id_type,
               email_verified, document_status, rejection_reason,
               doc_submitted_at, doc_reviewed_at, account_status,
               shop_name, address, created_at
        FROM users WHERE 1=1
    """
    args = []
    if role_filter and role_filter != "all":
        sql += " AND role=?"
        args.append(role_filter)
    if doc_filter and doc_filter != "all":
        sql += " AND document_status=?"
        args.append(doc_filter)
    if acc_filter and acc_filter != "all":
        sql += " AND account_status=?"
        args.append(acc_filter)
    if q:
        like = f"%{q}%"
        sql += " AND (name LIKE ? OR email LIKE ? OR phone LIKE ? OR shop_name LIKE ?)"
        args.extend([like, like, like, like])
    sql += " ORDER BY id DESC"

    users = [dict(r) for r in conn.execute(sql, args).fetchall()]
    for usr in users:
        usr["email_verified"] = bool(usr["email_verified"])
    return jsonify(users)


@app.put("/api/admin/users/<int:user_id>/status")
def admin_update_user_status(user_id):
    admin_u, err = require_auth(roles="admin")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    new_status = (d.get("account_status") or "").strip().lower()
    if new_status not in ("active", "suspended"):
        return jsonify(error="Invalid account status."), 400
    if user_id == admin_u["id"]:
        return jsonify(error="You cannot change your own admin account status."), 400

    conn = db()
    target = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target:
        return jsonify(error="User not found."), 404
    if target["role"] == "admin":
        return jsonify(error="Cannot modify another admin account status here."), 403

    conn.execute("UPDATE users SET account_status=?, updated_at=? WHERE id=?", (new_status, now_iso(), user_id))
    conn.commit()
    return jsonify(ok=True, account_status=new_status)


@app.get("/api/admin/verifications")
def admin_list_verifications():
    _, err = require_auth(roles="admin")
    if err:
        return err
    conn = db()
    status_filter = (request.args.get("status") or "").strip().lower()
    sql = """
        SELECT id, name, email, role, phone, age, gender, id_type,
               email_verified, document_status, rejection_reason,
               doc_submitted_at, doc_reviewed_at, account_status,
               shop_name, address, created_at
        FROM users
        WHERE role IN ('user', 'owner')
    """
    args = []
    if status_filter and status_filter != "all":
        sql += " AND document_status=?"
        args.append(status_filter)
    sql += """
        ORDER BY CASE document_status
            WHEN 'pending_review' THEN 1
            WHEN 'rejected' THEN 2
            WHEN 'not_submitted' THEN 3
            WHEN 'approved' THEN 4
            ELSE 5
        END, id DESC
    """
    users = [dict(r) for r in conn.execute(sql, args).fetchall()]
    for usr in users:
        usr["email_verified"] = bool(usr["email_verified"])
        usr["documents"] = [
            dict(doc)
            for doc in conn.execute(
                "SELECT id,doc_type,doc_label,original_filename,mime_type,file_size,status,verification_note,rejection_reason,uploaded_at,reviewed_at FROM documents WHERE user_id=? ORDER BY id DESC",
                (usr["id"],),
            ).fetchall()
        ]
    return jsonify(users)


@app.post("/api/admin/verifications/<int:user_id>/approve")
def admin_approve_verification(user_id):
    admin_u, err = require_auth(roles="admin")
    if err:
        return err
    conn = db()
    target = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target:
        return jsonify(error="User not found."), 404
    has_doc = conn.execute("SELECT 1 FROM documents WHERE user_id=? LIMIT 1", (user_id,)).fetchone()
    if not has_doc:
        return jsonify(error="Cannot approve verification before user uploads identity documents."), 400

    now = now_iso()
    conn.execute(
        """UPDATE users
           SET document_status='approved', verification_status='verified',
               rejection_reason='', doc_reviewed_at=?, doc_reviewed_by=?, updated_at=?
           WHERE id=?""",
        (now, admin_u["id"], now, user_id),
    )
    conn.execute(
        """UPDATE documents
           SET status='approved', rejection_reason='', reviewed_by=?, reviewed_at=?
           WHERE user_id=? AND status='pending_review'""",
        (admin_u["id"], now, user_id),
    )
    conn.execute(
        "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
        (user_id, "approval", "Your identity documents have been approved by SettleIn Admin. You can now send direct enquiries.", 0, now),
    )
    conn.commit()
    return jsonify(ok=True, message=f"Verification approved for {target['name']}.")


@app.post("/api/admin/verifications/<int:user_id>/reject")
def admin_reject_verification(user_id):
    admin_u, err = require_auth(roles="admin")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    reason = (d.get("reason") or "").strip()
    if len(reason) < 4:
        return jsonify(error="Please provide a clear rejection reason (at least 4 characters)."), 400

    conn = db()
    target = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target:
        return jsonify(error="User not found."), 404

    now = now_iso()
    conn.execute(
        """UPDATE users
           SET document_status='rejected', verification_status='rejected',
               rejection_reason=?, doc_reviewed_at=?, doc_reviewed_by=?, updated_at=?
           WHERE id=?""",
        (reason, now, admin_u["id"], now, user_id),
    )
    conn.execute(
        """UPDATE documents
           SET status='rejected', rejection_reason=?, reviewed_by=?, reviewed_at=?
           WHERE user_id=? AND status='pending_review'""",
        (reason, admin_u["id"], now, user_id),
    )
    conn.execute(
        "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
        (user_id, "warning", f"Document verification rejected: {reason}. Please resubmit a valid document on your Profile page.", 0, now),
    )
    conn.commit()
    return jsonify(ok=True, message=f"Verification rejected for {target['name']}.")


@app.get("/api/admin/listings")
def admin_list_listings():
    _, err = require_auth(roles="admin")
    if err:
        return err
    conn = db()
    cat = (request.args.get("cat") or "").strip().lower()
    mod = (request.args.get("moderation_status") or "").strip().lower()
    q = (request.args.get("q") or "").strip()

    sql = """
        SELECT l.*,
               COALESCE(u.name, 'SettleIn Guide') AS owner_name,
               COALESCE(u.email, '') AS owner_email,
               (SELECT COUNT(*) FROM reports rp WHERE rp.listing_id=l.id AND rp.status='open') AS open_reports,
               (SELECT COUNT(*) FROM enquiries e WHERE e.listing_id=l.id) AS enq_count
        FROM listings l
        LEFT JOIN users u ON u.id=l.owner_id
        WHERE 1=1
    """
    args = []
    if cat and cat != "all":
        sql += " AND l.cat=?"
        args.append(cat)
    if mod and mod != "all":
        sql += " AND COALESCE(l.moderation_status,'approved')=?"
        args.append(mod)
    if q:
        like = f"%{q}%"
        sql += " AND (l.name LIKE ? OR l.area LIKE ? OR COALESCE(u.name,'') LIKE ?)"
        args.extend([like, like, like])
    sql += " ORDER BY open_reports DESC, l.id DESC"
    return jsonify([dict(r) for r in conn.execute(sql, args).fetchall()])


@app.put("/api/admin/listings/<int:listing_id>/moderation")
def admin_moderate_listing(listing_id):
    _, err = require_auth(roles="admin")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    conn = db()
    listing = conn.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
    if not listing:
        return jsonify(error="Listing not found."), 404

    status = (d.get("status") or listing["status"] or "active").strip().lower()
    mod_status = (d.get("moderation_status") or listing["moderation_status"] or "approved").strip().lower()
    if status not in ("active", "full", "hidden"):
        return jsonify(error="Invalid listing status."), 400
    if mod_status not in ("approved", "flagged", "removed"):
        return jsonify(error="Invalid moderation status."), 400

    conn.execute(
        "UPDATE listings SET status=?, moderation_status=?, updated_at=? WHERE id=?",
        (status, mod_status, now_iso(), listing_id),
    )
    if listing["owner_id"] and mod_status == "removed":
        conn.execute(
            "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
            (listing["owner_id"], "warning", f"Your listing '{listing['name']}' was removed by moderation.", 0, now_iso()),
        )
    conn.commit()
    return jsonify(ok=True)


@app.delete("/api/admin/listings/<int:listing_id>")
def admin_delete_listing(listing_id):
    _, err = require_auth(roles="admin")
    if err:
        return err
    conn = db()
    deleted = conn.execute("DELETE FROM listings WHERE id=?", (listing_id,)).rowcount
    if not deleted:
        return jsonify(error="Listing not found."), 404
    conn.commit()
    return jsonify(ok=True)


@app.get("/api/admin/reports")
def admin_list_reports():
    _, err = require_auth(roles="admin")
    if err:
        return err
    status_filter = (request.args.get("status") or "").strip().lower()
    sql = """
        SELECT rp.*,
               l.name AS listing_name, l.cat AS listing_cat, l.area AS listing_area,
               l.status AS listing_status, l.moderation_status AS listing_moderation_status,
               rep.name AS reporter_name, rep.email AS reporter_email,
               own.name AS owner_name, own.email AS owner_email, own.account_status AS owner_account_status
        FROM reports rp
        LEFT JOIN listings l ON l.id = rp.listing_id
        LEFT JOIN users rep ON rep.id = rp.reporter_id
        LEFT JOIN users own ON own.id = rp.reported_user_id
        WHERE 1=1
    """
    args = []
    if status_filter and status_filter != "all":
        sql += " AND rp.status=?"
        args.append(status_filter)
    sql += " ORDER BY CASE rp.status WHEN 'open' THEN 1 ELSE 2 END, rp.id DESC"
    return jsonify([dict(r) for r in db().execute(sql, args).fetchall()])


@app.post("/api/admin/reports/<int:report_id>/resolve")
def admin_resolve_report(report_id):
    admin_u, err = require_auth(roles="admin")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    action = (d.get("action") or "dismiss").strip().lower()
    admin_note = (d.get("admin_note") or "").strip()

    conn = db()
    rp = conn.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
    if not rp:
        return jsonify(error="Report not found."), 404

    now = now_iso()
    new_report_status = "dismissed" if action == "dismiss" else "resolved"

    if action == "hide_listing" and rp["listing_id"]:
        conn.execute("UPDATE listings SET status='hidden', moderation_status='flagged', updated_at=? WHERE id=?", (now, rp["listing_id"]))
    elif action == "remove_listing" and rp["listing_id"]:
        conn.execute("UPDATE listings SET status='hidden', moderation_status='removed', updated_at=? WHERE id=?", (now, rp["listing_id"]))
    elif action == "suspend_owner" and rp["reported_user_id"]:
        conn.execute("UPDATE users SET account_status='suspended', updated_at=? WHERE id=? AND role!='admin'", (now, rp["reported_user_id"]))
        if rp["listing_id"]:
            conn.execute("UPDATE listings SET status='hidden', moderation_status='removed', updated_at=? WHERE id=?", (now, rp["listing_id"]))

    conn.execute(
        "UPDATE reports SET status=?, admin_note=?, resolved_by=?, resolved_at=? WHERE id=?",
        (new_report_status, admin_note, admin_u["id"], now, report_id),
    )
    conn.commit()
    return jsonify(ok=True, status=new_report_status)


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
