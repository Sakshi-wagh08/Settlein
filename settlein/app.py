import hashlib
import json
import os
import re
import secrets
import smtplib
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from io import BytesIO

from flask import Flask, g, jsonify, request, send_from_directory, session
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from data import AREA_COORDS, BUS_ROUTES, LISTINGS, METRO_LINES, find_best_routes
from config import get_config
from db import backup_database, get_connection, init_schema, migrate_existing_data
from routes_admin import admin_bp
from routes_docs import docs_bp
from routes_map import map_bp
from security import verified_owner_required

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "settlein.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__, static_folder="static", static_url_path="")
app.config.from_object(get_config())
os.makedirs(app.config["PRIVATE_UPLOAD_DIR"], exist_ok=True)
os.makedirs(app.config["PUBLIC_MEDIA_DIR"], exist_ok=True)
app.secret_key = app.config["SECRET_KEY"]
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB total request cap

app.register_blueprint(docs_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(map_bp)

ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".pdf"}
MAX_FILE_BYTES = 5 * 1024 * 1024
MIN_FILE_BYTES = 200


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def db():
    if "db" not in g:
        g.db = get_connection(app.config["DB_PATH"])
    return g.db


@app.before_request
def _attach_db():
    db()


@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def _ensure_column(conn, table, column, definition):
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'bachelor',
            phone TEXT DEFAULT '',
            age INTEGER,
            gender TEXT DEFAULT '',
            id_type TEXT DEFAULT '',
            verification_status TEXT DEFAULT 'pending',
            otp_verified INTEGER DEFAULT 0,
            shop_name TEXT DEFAULT '',
            address TEXT DEFAULT '',
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS otp_codes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            purpose TEXT NOT NULL DEFAULT 'register',
            code_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            attempts INTEGER DEFAULT 0,
            verified INTEGER DEFAULT 0,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS documents(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            doc_type TEXT NOT NULL,
            doc_label TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            status TEXT DEFAULT 'verified',
            verification_note TEXT DEFAULT '',
            uploaded_at TEXT
        );

        CREATE TABLE IF NOT EXISTS listings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cat TEXT NOT NULL,
            name TEXT NOT NULL,
            area TEXT NOT NULL,
            price INTEGER DEFAULT 0,
            unit TEXT DEFAULT '',
            rating REAL DEFAULT 4.0,
            info TEXT DEFAULT '',
            lat REAL DEFAULT 18.5204,
            lng REAL DEFAULT 73.8567,
            owner_id INTEGER,
            address TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            amenities TEXT DEFAULT '',
            sharing_type TEXT DEFAULT '',
            timings TEXT DEFAULT '',
            status TEXT DEFAULT 'active',
            views INTEGER DEFAULT 0,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS saved(
            user_id INTEGER NOT NULL,
            listing_id INTEGER NOT NULL,
            UNIQUE(user_id, listing_id)
        );

        CREATE TABLE IF NOT EXISTS enquiries(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL,
            owner_id INTEGER,
            bachelor_id INTEGER NOT NULL,
            bachelor_name TEXT NOT NULL,
            bachelor_email TEXT NOT NULL,
            bachelor_phone TEXT DEFAULT '',
            message TEXT NOT NULL,
            move_in_date TEXT DEFAULT '',
            status TEXT DEFAULT 'Pending',
            owner_reply TEXT DEFAULT '',
            replied_at TEXT DEFAULT '',
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS reviews(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            rating INTEGER NOT NULL,
            comment TEXT NOT NULL,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT DEFAULT 'info',
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT
        );
        """
    )

    # Migrate existing tables safely if settlein.db existed from earlier version
    for col, defn in [
        ("role", "TEXT DEFAULT 'bachelor'"),
        ("phone", "TEXT DEFAULT ''"),
        ("age", "INTEGER"),
        ("gender", "TEXT DEFAULT ''"),
        ("id_type", "TEXT DEFAULT ''"),
        ("verification_status", "TEXT DEFAULT 'pending'"),
        ("otp_verified", "INTEGER DEFAULT 0"),
        ("shop_name", "TEXT DEFAULT ''"),
        ("address", "TEXT DEFAULT ''"),
        ("created_at", "TEXT"),
    ]:
        _ensure_column(conn, "users", col, defn)

    for col, defn in [
        ("owner_id", "INTEGER"),
        ("address", "TEXT DEFAULT ''"),
        ("phone", "TEXT DEFAULT ''"),
        ("amenities", "TEXT DEFAULT ''"),
        ("sharing_type", "TEXT DEFAULT ''"),
        ("timings", "TEXT DEFAULT ''"),
        ("status", "TEXT DEFAULT 'active'"),
        ("views", "INTEGER DEFAULT 0"),
        ("created_at", "TEXT"),
    ]:
        _ensure_column(conn, "listings", col, defn)

    # Seed listings if empty
    if not conn.execute("SELECT 1 FROM listings LIMIT 1").fetchone():
        conn.executemany(
            "INSERT INTO listings(cat,name,area,price,unit,rating,info,lat,lng,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            [(*row, now_iso()) for row in LISTINGS],
        )

    # Ensure a demo owner account exists and owns the Katraj sample properties if no owner exists
    if not conn.execute("SELECT 1 FROM users WHERE role='owner' LIMIT 1").fetchone():
        conn.execute(
            """INSERT INTO users(name,email,password,role,phone,verification_status,otp_verified,shop_name,address,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                "Rahul Sharma",
                "owner@settlein.com",
                generate_password_hash("Owner@123"),
                "owner",
                "+91 98765 43210",
                "verified",
                1,
                "Sai PG & Mess",
                "Katraj, Pune",
                now_iso(),
            ),
        )
        owner_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "UPDATE listings SET owner_id=?, views=350, phone='+91 98765 43210' WHERE area='Katraj' AND cat IN ('pg','mess')",
            (owner_id,),
        )
        # Seed sample enquiry & review for demo owner
        katraj_pg = conn.execute("SELECT id FROM listings WHERE owner_id=? LIMIT 1", (owner_id,)).fetchone()
        if katraj_pg:
            lid = katraj_pg["id"]
            conn.execute(
                """INSERT INTO enquiries(listing_id,owner_id,bachelor_id,bachelor_name,bachelor_email,bachelor_phone,message,move_in_date,status,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (lid, owner_id, 0, "Akash Patil", "akash@student.edu", "9822011223", "Is 2-sharing room available from next month with WiFi?", "2026-12-15", "Pending", now_iso()),
            )
            conn.execute(
                """INSERT INTO reviews(listing_id,user_id,user_name,rating,comment,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (lid, 0, "Sneha More", 5, "Clean rooms, reliable WiFi and hygienic mess nearby!", now_iso()),
            )
            conn.execute(
                "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
                (owner_id, "enquiry", "New enquiry from Akash Patil for your Katraj listing", 0, now_iso()),
            )

    conn.commit()
    conn.close()


# -------------------- HELPERS --------------------
def email_valid(email: str) -> bool:
    return bool(re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$", email or ""))


def send_otp_email(to_email: str, code: str) -> bool:
    host = os.environ.get("SMTP_HOST")
    user = os.environ.get("SMTP_USER")
    pw = os.environ.get("SMTP_PASS")
    port = int(os.environ.get("SMTP_PORT", "587"))
    if not (host and user and pw):
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = "SettleIn Verification OTP"
        msg["From"] = user
        msg["To"] = to_email
        msg.set_content(f"Your SettleIn 6-digit verification OTP is: {code}\nValid for 5 minutes.")
        with smtplib.SMTP(host, port, timeout=10) as server:
            server.starttls()
            server.login(user, pw)
            server.send_message(msg)
        return True
    except Exception:
        return False


def verify_otp_record(conn, email: str, code: str, purpose: str):
    email = (email or "").strip().lower()
    code = (code or "").strip()
    if not re.match(r"^\d{6}$", code):
        return False, "Enter a valid 6-digit OTP"
    row = conn.execute(
        "SELECT * FROM otp_codes WHERE email=? AND purpose=? ORDER BY id DESC LIMIT 1",
        (email, purpose),
    ).fetchone()
    if not row:
        return False, "Please request an OTP first"
    if int(time.time()) > row["expires_at"]:
        return False, "OTP has expired. Please resend a new OTP"
    if row["attempts"] >= 5:
        return False, "Too many wrong OTP attempts. Please request a new OTP"
    if check_password_hash(row["code_hash"], code):
        conn.execute("UPDATE otp_codes SET verified=1 WHERE id=?", (row["id"],))
        conn.commit()
        return True, "OTP verified successfully"
    conn.execute("UPDATE otp_codes SET attempts=attempts+1 WHERE id=?", (row["id"],))
    conn.commit()
    return False, "Incorrect OTP. Please try again"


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

    # Magic-byte header verification
    mime = "application/octet-stream"
    note = ""
    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            return None, f"{doc_label}: Invalid PDF file signature"
        mime = "application/pdf"
        note = f"Verified PDF document ({round(size / 1024, 1)} KB)"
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
            note = f"Verified {ext.upper().lstrip('.')} image ({w}x{h}px, {round(size / 1024, 1)} KB)"
        except Exception:
            return None, f"{doc_label}: Image file is unreadable or damaged"

    sha256 = hashlib.sha256(data).hexdigest()
    user_dir = os.path.join(UPLOAD_DIR, str(user_id))
    os.makedirs(user_dir, exist_ok=True)
    safe_name = f"{doc_type}_{uuid.uuid4().hex[:10]}{ext}"
    rel_path = os.path.join(str(user_id), safe_name)
    abs_path = os.path.join(UPLOAD_DIR, rel_path)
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
        "status": "verified",
        "verification_note": note,
        "uploaded_at": now_iso(),
    }, None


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


def require_auth(role=None):
    uid = session.get("uid")
    if not uid:
        return None, (jsonify(error="Please login first"), 401)
    user = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not user:
        session.clear()
        return None, (jsonify(error="Session expired"), 401)
    if role and user["role"] != role:
        return None, (jsonify(error=f"Access restricted to {role} accounts"), 403)
    return user, None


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
            "uploaded_at": d["uploaded_at"],
        }
        for d in conn.execute("SELECT * FROM documents WHERE user_id=? ORDER BY id DESC", (u["id"],)).fetchall()
    ]
    return {
        "id": u["id"],
        "name": u["name"],
        "email": u["email"],
        "role": u["role"] or "bachelor",
        "phone": u["phone"] or "",
        "age": u["age"],
        "gender": u["gender"] or "",
        "id_type": u["id_type"] or "",
        "verification_status": u["verification_status"] or "pending",
        "otp_verified": bool(u["otp_verified"]),
        "shop_name": u["shop_name"] or "",
        "address": u["address"] or "",
        "documents": docs,
    }


# -------------------- STATIC ENTRY --------------------
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "login.html")


# -------------------- OTP & AUTHENTICATION --------------------
@app.post("/api/otp/send")
def otp_send():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    purpose = (d.get("purpose") or "register").strip().lower()
    if not email_valid(email):
        return jsonify(error="Please enter a valid email address"), 400
    if purpose not in ("register", "login"):
        purpose = "register"

    conn = db()
    existing = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
    if purpose == "register" and existing:
        return jsonify(error="This email is already registered. Switch to Login tab."), 409
    if purpose == "login" and not existing:
        return jsonify(error="No account found with this email."), 404

    code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = int(time.time()) + 300
    conn.execute(
        "INSERT INTO otp_codes(email,purpose,code_hash,expires_at,attempts,verified,created_at) VALUES(?,?,?,?,0,0,?)",
        (email, purpose, generate_password_hash(code), expires_at, now_iso()),
    )
    conn.commit()

    sent_email = send_otp_email(email, code)
    print(f"[SettleIn OTP] {email} ({purpose}) -> {code}")
    resp = {
        "ok": True,
        "message": f"OTP sent to {email}" if sent_email else f"OTP generated for {email} (local preview)",
        "expires_in": 300,
        "delivery": "email" if sent_email else "local-preview",
    }
    if not sent_email:
        resp["demo_otp"] = code
    return jsonify(resp)


@app.post("/api/otp/verify")
def otp_verify():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    code = (d.get("code") or "").strip()
    purpose = (d.get("purpose") or "register").strip().lower()
    ok, msg = verify_otp_record(db(), email, code, purpose)
    if not ok:
        return jsonify(verified=False, error=msg), 400
    return jsonify(verified=True, message=msg)


@app.post("/api/auth/register/bachelor")
def register_bachelor():
    f = request.form
    name = (f.get("name") or "").strip()
    email = (f.get("email") or "").strip().lower()
    password = f.get("password") or ""
    phone = (f.get("phone") or "").strip()
    gender = (f.get("gender") or "").strip()
    id_type = (f.get("id_type") or "College ID").strip()
    otp_code = (f.get("otp_code") or "").strip()
    try:
        age = int(f.get("age") or 0)
    except ValueError:
        age = 0

    if len(name) < 3:
        return jsonify(error="Full name must be at least 3 characters"), 400
    if not (16 <= age <= 60):
        return jsonify(error="Age must be between 16 and 60"), 400
    if not gender:
        return jsonify(error="Please select your gender"), 400
    if not email_valid(email):
        return jsonify(error="Invalid email address"), 400
    if len(password) < 8:
        return jsonify(error="Password must be at least 8 characters"), 400

    conn = db()
    if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        return jsonify(error="Email already registered. Please login."), 409

    ok_otp, otp_msg = verify_otp_record(conn, email, otp_code, "register")
    if not ok_otp:
        return jsonify(error=otp_msg), 400

    id_file = request.files.get("id_file")
    if not id_file:
        return jsonify(error=f"Please upload your {id_type} document for verification"), 400

    cur = conn.execute(
        """INSERT INTO users(name,email,password,role,phone,age,gender,id_type,verification_status,otp_verified,created_at)
           VALUES(?,?,?,?,?,?,?,?,'verified',1,?)""",
        (name, email, generate_password_hash(password), "bachelor", phone, age, gender, id_type, now_iso()),
    )
    uid = cur.lastrowid

    doc_meta, doc_err = verify_and_store_document(id_file, uid, "bachelor_id", id_type)
    if doc_err:
        conn.rollback()
        return jsonify(error=doc_err), 400

    conn.execute(
        """INSERT INTO documents(user_id,doc_type,doc_label,original_filename,stored_path,mime_type,file_size,sha256,status,verification_note,uploaded_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (
            uid,
            doc_meta["doc_type"],
            doc_meta["doc_label"],
            doc_meta["original_filename"],
            doc_meta["stored_path"],
            doc_meta["mime_type"],
            doc_meta["file_size"],
            doc_meta["sha256"],
            doc_meta["status"],
            doc_meta["verification_note"],
            doc_meta["uploaded_at"],
        ),
    )
    conn.commit()

    session["uid"] = uid
    session["name"] = name
    session["role"] = "bachelor"
    u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return jsonify(ok=True, redirect="home.html", user=user_payload(u, conn))


@app.post("/api/auth/register/owner")
def register_owner():
    f = request.form
    name = (f.get("name") or "").strip()
    email = (f.get("email") or "").strip().lower()
    password = f.get("password") or ""
    phone = (f.get("phone") or "").strip()
    prop_type = (f.get("property_type") or "").strip()
    prop_name = (f.get("property_name") or "").strip()
    address = (f.get("address") or "").strip()
    area = (f.get("area") or "").strip() or "Pune"
    mess_detail = (f.get("mess_detail") or "").strip()
    amenities = (f.get("amenities") or "WiFi, Drinking Water, CCTV").strip()
    sharing_type = (f.get("sharing_type") or "").strip()
    timings = (f.get("timings") or "").strip()
    otp_code = (f.get("otp_code") or "").strip()
    try:
        price = max(0, int(f.get("price") or 0))
    except ValueError:
        price = 0

    try:
        services = json.loads(f.get("services") or "[]")
        if not isinstance(services, list):
            services = []
    except Exception:
        services = [s.strip() for s in (f.get("services") or "").split(",") if s.strip()]

    if len(name) < 2:
        return jsonify(error="Owner name must be at least 2 characters"), 400
    if not email_valid(email):
        return jsonify(error="Invalid email address"), 400
    if len(password) < 8:
        return jsonify(error="Password must be at least 8 characters"), 400
    if not prop_type or len(prop_name) < 2 or len(address) < 4:
        return jsonify(error="Please fill property type, name, and full address"), 400
    if not services:
        services = [prop_type]

    conn = db()
    if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        return jsonify(error="Email already registered. Please login."), 409

    ok_otp, otp_msg = verify_otp_record(conn, email, otp_code, "register")
    if not ok_otp:
        return jsonify(error=otp_msg), 400

    # Check required documents
    is_pg = prop_type == "PG" or "PG" in services
    is_flat = prop_type == "Flat" or "Flat" in services
    is_mess = prop_type == "Mess" or "Mess" in services

    idproof_file = request.files.get("idproof")
    pgreg_file = request.files.get("pgreg")
    flat_file = request.files.get("flat")
    mess_file = request.files.get("mess")

    if not idproof_file:
        return jsonify(error="Property Identity Proof document is required"), 400
    if is_pg and not pgreg_file:
        return jsonify(error="PG Registration Document is required"), 400
    if is_flat and not flat_file:
        return jsonify(error="Flat Ownership Proof is required"), 400
    if is_mess and (not mess_detail or not mess_file):
        return jsonify(error="Mess details and FSSAI/Licence proof are required for Mess owners"), 400

    cur = conn.execute(
        """INSERT INTO users(name,email,password,role,phone,id_type,verification_status,otp_verified,shop_name,address,created_at)
           VALUES(?,?,?,?,?,'Owner KYC','verified',1,?,?,?)""",
        (name, email, generate_password_hash(password), "owner", phone, prop_name, f"{address}, {area}", now_iso()),
    )
    uid = cur.lastrowid

    doc_specs = [("idproof", "Property Identity Proof", idproof_file)]
    if pgreg_file:
        doc_specs.append(("pgreg", "PG Registration Document", pgreg_file))
    if flat_file:
        doc_specs.append(("flat", "Flat Ownership Proof", flat_file))
    if mess_file:
        doc_specs.append(("mess", "Mess FSSAI / Licence Proof", mess_file))

    for dtype, dlabel, fobj in doc_specs:
        meta, err = verify_and_store_document(fobj, uid, dtype, dlabel)
        if err:
            conn.rollback()
            return jsonify(error=err), 400
        conn.execute(
            """INSERT INTO documents(user_id,doc_type,doc_label,original_filename,stored_path,mime_type,file_size,sha256,status,verification_note,uploaded_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uid,
                meta["doc_type"],
                meta["doc_label"],
                meta["original_filename"],
                meta["stored_path"],
                meta["mime_type"],
                meta["file_size"],
                meta["sha256"],
                meta["status"],
                meta["verification_note"],
                meta["uploaded_at"],
            ),
        )

    lat, lng = resolve_coords(area or address, f.get("lat"), f.get("lng"))
    base_cat = "mess" if prop_type == "Mess" else "pg"
    default_price = price if price > 0 else (2800 if base_cat == "mess" else 6500)
    info_parts = [f"{prop_type} by {name}", address]
    if sharing_type:
        info_parts.append(sharing_type)
    if amenities:
        info_parts.append(amenities)
    if prop_type == "Mess" and mess_detail:
        info_parts.append(mess_detail)

    conn.execute(
        """INSERT INTO listings(cat,name,area,price,unit,rating,info,lat,lng,owner_id,address,phone,amenities,sharing_type,timings,status,views,created_at)
           VALUES(?,?,?,?,?,4.5,?,?,?,?,?,?,?,?,?,'active',1,?)""",
        (
            base_cat,
            prop_name,
            area,
            default_price,
            "month",
            " | ".join(info_parts),
            lat,
            lng,
            uid,
            address,
            phone,
            amenities,
            sharing_type or prop_type,
            timings,
            now_iso(),
        ),
    )

    # If owner selected Mess as an additional service alongside PG/Flat/Hotel, create Mess listing too
    if is_mess and prop_type != "Mess":
        conn.execute(
            """INSERT INTO listings(cat,name,area,price,unit,rating,info,lat,lng,owner_id,address,phone,amenities,sharing_type,timings,status,views,created_at)
               VALUES('mess',?,?,?,?,4.5,?,?,?,?,?,?,?,'Mess Service',?,'active',1,?)""",
            (
                f"{prop_name} Mess",
                area,
                2800,
                "month",
                mess_detail or f"Hygienic mess at {prop_name}, {address}",
                lat,
                lng,
                uid,
                address,
                phone,
                "Home Food, Tiffin",
                timings or "8 AM - 10 PM",
                now_iso(),
            ),
        )

    conn.execute(
        "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
        (uid, "approval", f"Welcome {name}! Your OTP & documents are verified and '{prop_name}' is live on SettleIn.", 0, now_iso()),
    )
    conn.commit()

    session["uid"] = uid
    session["name"] = name
    session["role"] = "owner"
    u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return jsonify(ok=True, redirect="owner.html", user=user_payload(u, conn))


@app.post("/api/auth/login")
def auth_login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    otp_code = (d.get("otp_code") or "").strip()
    wanted_role = (d.get("role") or "").strip().lower()

    if not email_valid(email):
        return jsonify(error="Please enter a valid email address"), 400

    conn = db()
    u = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u:
        return jsonify(error="No account found with that email"), 401

    actual_role = u["role"] or "bachelor"
    if wanted_role and actual_role != wanted_role:
        return jsonify(error=f"This email is registered as {actual_role.title()}. Please switch role tab to {actual_role.title()}."), 403

    if otp_code:
        ok_otp, otp_msg = verify_otp_record(conn, email, otp_code, "login")
        if not ok_otp:
            return jsonify(error=otp_msg), 401
    else:
        if not password or not check_password_hash(u["password"], password):
            return jsonify(error="Wrong email or password"), 401

    session["uid"] = u["id"]
    session["name"] = u["name"]
    session["role"] = actual_role
    redirect_to = "owner.html" if actual_role == "owner" else "home.html"
    return jsonify(ok=True, redirect=redirect_to, user=user_payload(u, conn))


# Legacy compatibility endpoints
@app.post("/api/signup")
def legacy_signup():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    name = (d.get("name") or "").strip()
    pw = d.get("password") or ""
    if not (name and email_valid(email) and len(pw) >= 6):
        return jsonify(error="Valid name, email and password required"), 400
    conn = db()
    try:
        conn.execute(
            "INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,'bachelor',?)",
            (name, email, generate_password_hash(pw), now_iso()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify(error="Email already registered"), 400
    u = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    session["uid"], session["name"], session["role"] = u["id"], u["name"], "bachelor"
    return jsonify(name=u["name"], role="bachelor")


@app.post("/api/login")
def legacy_login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    pw = d.get("password") or ""
    u = db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u or not check_password_hash(u["password"], pw):
        return jsonify(error="Wrong email or password"), 401
    session["uid"], session["name"], session["role"] = u["id"], u["name"], (u["role"] or "bachelor")
    return jsonify(name=u["name"], role=session["role"])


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


@app.get("/api/documents/<int:doc_id>/file")
def view_document(doc_id):
    u, err = require_auth()
    if err:
        return err
    doc = db().execute("SELECT * FROM documents WHERE id=? AND user_id=?", (doc_id, u["id"])).fetchone()
    if not doc:
        return jsonify(error="Document not found"), 404
    abs_path = os.path.join(UPLOAD_DIR, doc["stored_path"])
    if not os.path.isfile(abs_path):
        return jsonify(error="File missing on server"), 404
    return send_from_directory(os.path.dirname(abs_path), os.path.basename(abs_path), mimetype=doc["mime_type"])


# -------------------- LISTINGS, SAVED, ENQUIRIES, REVIEWS --------------------
@app.get("/api/listings")
def listings():
    conn = db()
    cat = (request.args.get("cat") or "").strip().lower()
    q = (request.args.get("q") or "").strip()
    area = (request.args.get("area") or "").strip()
    max_price = request.args.get("max_price")
    tag = (request.args.get("tag") or "").strip()

    sql = """
        SELECT l.*,
               COALESCE(u.name, 'SettleIn Verified') AS owner_name,
               (SELECT COUNT(*) FROM reviews r WHERE r.listing_id = l.id) AS review_count
        FROM listings l
        LEFT JOIN users u ON u.id = l.owner_id
        WHERE COALESCE(l.status, 'active') != 'hidden'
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
        """SELECT l.*, COALESCE(u.name, 'SettleIn Partner') AS owner_name, COALESCE(u.phone, l.phone) AS contact_phone
           FROM listings l LEFT JOIN users u ON u.id=l.owner_id WHERE l.id=?""",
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
                  (SELECT COUNT(*) FROM reviews r WHERE r.listing_id = l.id) AS review_count
           FROM listings l JOIN saved s ON s.listing_id=l.id
           WHERE s.user_id=? ORDER BY l.rating DESC""",
        (u["id"],),
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.post("/api/enquiries")
def create_enquiry():
    u, err = require_auth()
    if err:
        return err
    d = request.get_json(silent=True) or {}
    try:
        listing_id = int(d.get("listing_id") or 0)
    except (TypeError, ValueError):
        listing_id = 0
    message = (d.get("message") or "").strip()
    phone = (d.get("phone") or u["phone"] or "").strip()
    move_in = (d.get("move_in_date") or "").strip()

    if not listing_id or len(message) < 4:
        return jsonify(error="Please enter your enquiry message (at least 4 characters)"), 400

    conn = db()
    listing = conn.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
    if not listing:
        return jsonify(error="Property/service not found"), 404

    conn.execute(
        """INSERT INTO enquiries(listing_id,owner_id,bachelor_id,bachelor_name,bachelor_email,bachelor_phone,message,move_in_date,status,created_at)
           VALUES(?,?,?,?,?,?,?,?,'Pending',?)""",
        (listing_id, listing["owner_id"], u["id"], u["name"], u["email"], phone, message, move_in, now_iso()),
    )
    if listing["owner_id"]:
        conn.execute(
            "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
            (listing["owner_id"], "enquiry", f"New enquiry from {u['name']} for {listing['name']}", 0, now_iso()),
        )
    conn.commit()
    return jsonify(ok=True, message=f"Enquiry sent to {listing['name']}!")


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
        return jsonify(error="Select 1-5 stars and write a short review"), 400

    conn = db()
    listing = conn.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
    if not listing:
        return jsonify(error="Listing not found"), 404

    conn.execute(
        "INSERT INTO reviews(listing_id,user_id,user_name,rating,comment,created_at) VALUES(?,?,?,?,?,?)",
        (listing_id, u["id"], u["name"], rating, comment, now_iso()),
    )
    avg_row = conn.execute("SELECT AVG(rating) AS avg_r FROM reviews WHERE listing_id=?", (listing_id,)).fetchone()
    if avg_row and avg_row["avg_r"]:
        new_avg = round((float(listing["rating"] or 4.0) + float(avg_row["avg_r"])) / 2, 1)
        conn.execute("UPDATE listings SET rating=? WHERE id=?", (min(5.0, new_avg), listing_id))
    if listing["owner_id"]:
        conn.execute(
            "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
            (listing["owner_id"], "review", f"New {rating}★ review from {u['name']} on {listing['name']}", 0, now_iso()),
        )
    conn.commit()
    return jsonify(ok=True)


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
                "• Find PGs/Flats: <i>'girls PG in Kothrud under 7000'</i><br>"
                "• Find Mess/Tiffin: <i>'veg mess in Katraj under 3000'</i><br>"
                "• Plan Metro & Bus routes: <i>'route from Kothrud to Viman Nagar'</i><br>"
                "• Locate Hospitals, Pharmacies, Laundries & Rentals."
            ),
            items=[],
            routes=[],
        )

    # Check if user is asking for transit directions between two areas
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
            lines.append(f"• <b>{r['mode']}</b> ({r['duration_min']} mins, {r['fare']}): {r['steps'][0]}")
        return jsonify(reply="<br>".join(lines), items=[], routes=top_routes)

    # Search database listings
    cat = next((c for c, kws in CATS.items() if any(w in m for w in kws)), None)
    area = ordered_areas[0] if ordered_areas else None
    nums = [int(n) for n in re.findall(r"\d{3,6}", m.replace(",", ""))]

    sql = "SELECT * FROM listings WHERE COALESCE(status,'active')!='hidden'"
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
        # Fallback keyword search across name/info/area
        words = [w for w in re.findall(r"[a-z]{3,}", m) if w not in ("find", "best", "near", "pune", "show", "want", "need")]
        if words:
            kw = f"%{words[0]}%"
            rows = [dict(r) for r in db().execute(sql + " AND (LOWER(name) LIKE ? OR LOWER(info) LIKE ? OR LOWER(area) LIKE ?) ORDER BY rating DESC LIMIT 5", args + [kw, kw, kw]).fetchall()]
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
    u, err = require_auth(role="owner")
    if err:
        return err
    conn = db()
    oid = u["id"]

    props = [
        dict(r)
        for r in conn.execute(
            """SELECT l.*,
                      (SELECT COUNT(*) FROM saved s WHERE s.listing_id=l.id) AS fav_count,
                      (SELECT COUNT(*) FROM enquiries e WHERE e.listing_id=l.id) AS enq_count,
                      (SELECT COUNT(*) FROM reviews r WHERE r.listing_id=l.id) AS rev_count
               FROM listings l WHERE l.owner_id=? ORDER BY l.id DESC""",
            (oid,),
        ).fetchall()
    ]

    enqs = [
        dict(r)
        for r in conn.execute(
            """SELECT e.*, l.name AS property_name, l.cat AS property_cat, l.area AS property_area
               FROM enquiries e JOIN listings l ON l.id=e.listing_id
               WHERE l.owner_id=? OR e.owner_id=?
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
    avg_rating = round(sum(r["rating"] for r in revs) / total_reviews, 1) if total_reviews else (
        round(sum(p.get("rating") or 4.5 for p in props) / len(props), 1) if props else 0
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
@verified_owner_required
def owner_add_property():
    u, err = require_auth(role="owner")
    if err:
        return err
    d = request.get_json(silent=True) or {}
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
    try:
        price = max(0, int(d.get("price") or 0))
    except (TypeError, ValueError):
        price = 0

    if len(name) < 2 or not area:
        return jsonify(error="Property/service name and Pune area are required"), 400

    lat, lng = resolve_coords(area, d.get("lat"), d.get("lng"))
    full_info = info or f"{name} in {area}"
    if sharing_type and sharing_type.lower() not in full_info.lower():
        full_info = f"{sharing_type}, {full_info}"
    if amenities and amenities.lower() not in full_info.lower():
        full_info = f"{full_info} | {amenities}"

    conn = db()
    cur = conn.execute(
        """INSERT INTO listings(cat,name,area,price,unit,rating,info,lat,lng,owner_id,address,phone,amenities,sharing_type,timings,status,views,created_at)
           VALUES(?,?,?,?,?,4.5,?,?,?,?,?,?,?,?,?,'active',1,?)""",
        (cat, name, area, price, unit, full_info, lat, lng, u["id"], address, phone, amenities, sharing_type, timings, now_iso()),
    )
    conn.execute(
        "INSERT INTO notifications(user_id,kind,message,is_read,created_at) VALUES(?,?,?,?,?)",
        (u["id"], "approval", f"Listing '{name}' ({cat.upper()}) is now live for bachelors!", 0, now_iso()),
    )
    conn.commit()
    return jsonify(ok=True, id=cur.lastrowid)


@app.put("/api/owner/properties/<int:prop_id>")
@verified_owner_required
def owner_update_property(prop_id):
    u, err = require_auth(role="owner")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    conn = db()
    prop = conn.execute("SELECT * FROM listings WHERE id=? AND owner_id=?", (prop_id, u["id"])).fetchone()
    if not prop:
        return jsonify(error="Property not found"), 404

    name = (d.get("name") or prop["name"]).strip()
    area = (d.get("area") or prop["area"]).strip()
    cat = (d.get("cat") or prop["cat"]).strip().lower()
    address = (d.get("address") if d.get("address") is not None else prop["address"]).strip()
    info = (d.get("info") if d.get("info") is not None else prop["info"]).strip()
    amenities = (d.get("amenities") if d.get("amenities") is not None else prop["amenities"]).strip()
    sharing_type = (d.get("sharing_type") if d.get("sharing_type") is not None else prop["sharing_type"]).strip()
    timings = (d.get("timings") if d.get("timings") is not None else prop["timings"]).strip()
    status = (d.get("status") or prop["status"] or "active").strip().lower()
    try:
        price = int(d["price"]) if "price" in d else prop["price"]
    except (TypeError, ValueError):
        price = prop["price"]
    lat, lng = resolve_coords(area, d.get("lat") or prop["lat"], d.get("lng") or prop["lng"])

    conn.execute(
        """UPDATE listings SET cat=?,name=?,area=?,price=?,info=?,lat=?,lng=?,address=?,amenities=?,sharing_type=?,timings=?,status=?
           WHERE id=? AND owner_id=?""",
        (cat, name, area, price, info, lat, lng, address, amenities, sharing_type, timings, status, prop_id, u["id"]),
    )
    conn.commit()
    return jsonify(ok=True)


@app.delete("/api/owner/properties/<int:prop_id>")
@verified_owner_required
def owner_delete_property(prop_id):
    u, err = require_auth(role="owner")
    if err:
        return err
    conn = db()
    deleted = conn.execute("DELETE FROM listings WHERE id=? AND owner_id=?", (prop_id, u["id"])).rowcount
    if not deleted:
        return jsonify(error="Property not found"), 404
    conn.commit()
    return jsonify(ok=True)


@app.post("/api/owner/enquiries/<int:enq_id>/reply")
def owner_reply_enquiry(enq_id):
    u, err = require_auth(role="owner")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    reply_text = (d.get("reply") or "").strip()
    status = (d.get("status") or "Replied").strip()
    if not reply_text:
        return jsonify(error="Please enter a reply message"), 400

    conn = db()
    enq = conn.execute(
        """SELECT e.* FROM enquiries e JOIN listings l ON l.id=e.listing_id
           WHERE e.id=? AND (l.owner_id=? OR e.owner_id=?)""",
        (enq_id, u["id"], u["id"]),
    ).fetchone()
    if not enq:
        return jsonify(error="Enquiry not found"), 404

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
    u, err = require_auth(role="owner")
    if err:
        return err
    conn = db()
    conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (u["id"],))
    conn.commit()
    return jsonify(ok=True)


@app.post("/api/owner/documents")
def owner_upload_document():
    u, err = require_auth(role="owner")
    if err:
        return err
    fobj = request.files.get("file")
    label = (request.form.get("doc_label") or "Additional Property Document").strip()
    meta, doc_err = verify_and_store_document(fobj, u["id"], "extra", label)
    if doc_err:
        return jsonify(error=doc_err), 400
    conn = db()
    conn.execute(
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
            meta["status"],
            meta["verification_note"],
            meta["uploaded_at"],
        ),
    )
    conn.commit()
    return jsonify(ok=True, document=meta)


@app.put("/api/owner/profile")
def owner_update_profile():
    u, err = require_auth(role="owner")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or u["name"]).strip()
    phone = (d.get("phone") if d.get("phone") is not None else u["phone"]).strip()
    shop_name = (d.get("shop_name") if d.get("shop_name") is not None else u["shop_name"]).strip()
    address = (d.get("address") if d.get("address") is not None else u["address"]).strip()
    conn = db()
    conn.execute(
        "UPDATE users SET name=?, phone=?, shop_name=?, address=? WHERE id=?",
        (name, phone, shop_name, address, u["id"]),
    )
    session["name"] = name
    conn.commit()
    return jsonify(ok=True)

@app.get("/media/listings/<path:filename>")
def serve_public_listing_media(filename):
    return send_from_directory(app.config["PUBLIC_MEDIA_DIR"], filename)


@app.cli.command("create-admin")
def create_admin_cmd():
    """Bootstrap an administrator account from env or interactive prompt."""
    import getpass
    email = (os.environ.get("SETTLEIN_ADMIN_EMAIL") or input("Admin email: ")).strip().lower()
    password = os.environ.get("SETTLEIN_ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    name = (os.environ.get("SETTLEIN_ADMIN_NAME") or "SettleIn Admin").strip()
    if not email or len(password) < 8:
        print("Error: valid email and password (>= 8 chars) required.")
        return
    conn = get_connection(app.config["DB_PATH"])
    init_schema(conn)
    existing = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
    if existing:
        conn.execute(
            "UPDATE users SET role='admin', password=?, verification_status='verified', otp_verified=1 WHERE id=?",
            (generate_password_hash(password), existing["id"]),
        )
        print(f"Updated existing user '{email}' to admin.")
    else:
        conn.execute(
            """INSERT INTO users(name, email, password, role, verification_status, otp_verified, created_at)
               VALUES (?, ?, ?, 'admin', 'verified', 1, ?)""",
            (name, email, generate_password_hash(password), now_iso()),
        )
        print(f"Created admin user '{email}'.")
    conn.commit()
    conn.close()


init_db()
with get_connection(app.config["DB_PATH"]) as _conn:
    backup_database(app.config["DB_PATH"])
    init_schema(_conn)
    migrate_existing_data(_conn)

if __name__ == "__main__":
    app.run(debug=True, port=5000)
