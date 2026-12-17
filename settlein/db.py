import os
import sqlite3
from datetime import datetime, timezone

from flask import current_app, g
from werkzeug.security import generate_password_hash

from data import LISTINGS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "settlein.db")


def now_iso():
    """Return current UTC timestamp in ISO-like format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_db_path():
    try:
        return current_app.config.get("DB_PATH") or os.environ.get("SETTLEIN_DB_PATH") or DEFAULT_DB_PATH
    except RuntimeError:
        return os.environ.get("SETTLEIN_DB_PATH") or DEFAULT_DB_PATH


def db():
    """Get per-request SQLite connection."""
    if "db" not in g:
        g.db = sqlite3.connect(get_db_path())
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _ensure_column(conn, table, column, definition):
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        return True
    return False


def init_db(db_path=None):
    """Initialize schema, run safe migrations, create indexes, and seed initial data."""
    path = db_path or get_db_path()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            phone TEXT DEFAULT '',
            age INTEGER,
            gender TEXT DEFAULT '',
            id_type TEXT DEFAULT '',
            verification_status TEXT DEFAULT 'not_submitted',
            otp_verified INTEGER DEFAULT 0,
            email_verified INTEGER DEFAULT 0,
            document_status TEXT DEFAULT 'not_submitted',
            rejection_reason TEXT DEFAULT '',
            doc_submitted_at TEXT DEFAULT '',
            doc_reviewed_at TEXT DEFAULT '',
            doc_reviewed_by INTEGER,
            account_status TEXT DEFAULT 'active',
            shop_name TEXT DEFAULT '',
            address TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS otp_codes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            purpose TEXT NOT NULL DEFAULT 'register',
            code_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            sent_at INTEGER DEFAULT 0,
            ip_address TEXT DEFAULT '',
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
            status TEXT DEFAULT 'pending_review',
            verification_note TEXT DEFAULT '',
            rejection_reason TEXT DEFAULT '',
            reviewed_by INTEGER,
            reviewed_at TEXT DEFAULT '',
            uploaded_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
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
            image_url TEXT DEFAULT '',
            status TEXT DEFAULT 'active',
            moderation_status TEXT DEFAULT 'approved',
            views INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT DEFAULT '',
            FOREIGN KEY(owner_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS saved(
            user_id INTEGER NOT NULL,
            listing_id INTEGER NOT NULL,
            UNIQUE(user_id, listing_id),
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(listing_id) REFERENCES listings(id) ON DELETE CASCADE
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
            created_at TEXT,
            FOREIGN KEY(listing_id) REFERENCES listings(id) ON DELETE CASCADE,
            FOREIGN KEY(bachelor_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS reviews(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            rating INTEGER NOT NULL,
            comment TEXT NOT NULL,
            created_at TEXT,
            FOREIGN KEY(listing_id) REFERENCES listings(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT DEFAULT 'info',
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS reports(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER,
            reported_user_id INTEGER,
            reporter_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            details TEXT DEFAULT '',
            status TEXT DEFAULT 'open',
            admin_note TEXT DEFAULT '',
            resolved_by INTEGER,
            resolved_at TEXT DEFAULT '',
            created_at TEXT,
            FOREIGN KEY(listing_id) REFERENCES listings(id) ON DELETE SET NULL,
            FOREIGN KEY(reporter_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """
    )

    # Safe column migrations for existing databases
    added_email_ver = _ensure_column(conn, "users", "email_verified", "INTEGER DEFAULT 0")
    added_doc_stat = _ensure_column(conn, "users", "document_status", "TEXT DEFAULT 'not_submitted'")
    _ensure_column(conn, "users", "rejection_reason", "TEXT DEFAULT ''")
    _ensure_column(conn, "users", "doc_submitted_at", "TEXT DEFAULT ''")
    _ensure_column(conn, "users", "doc_reviewed_at", "TEXT DEFAULT ''")
    _ensure_column(conn, "users", "doc_reviewed_by", "INTEGER")
    _ensure_column(conn, "users", "account_status", "TEXT DEFAULT 'active'")
    _ensure_column(conn, "users", "updated_at", "TEXT DEFAULT ''")

    # Legacy users table columns
    for col, defn in [
        ("role", "TEXT DEFAULT 'user'"),
        ("phone", "TEXT DEFAULT ''"),
        ("age", "INTEGER"),
        ("gender", "TEXT DEFAULT ''"),
        ("id_type", "TEXT DEFAULT ''"),
        ("verification_status", "TEXT DEFAULT 'not_submitted'"),
        ("otp_verified", "INTEGER DEFAULT 0"),
        ("shop_name", "TEXT DEFAULT ''"),
        ("address", "TEXT DEFAULT ''"),
        ("created_at", "TEXT"),
    ]:
        _ensure_column(conn, "users", col, defn)

    _ensure_column(conn, "otp_codes", "sent_at", "INTEGER DEFAULT 0")
    _ensure_column(conn, "otp_codes", "ip_address", "TEXT DEFAULT ''")

    _ensure_column(conn, "documents", "rejection_reason", "TEXT DEFAULT ''")
    _ensure_column(conn, "documents", "reviewed_by", "INTEGER")
    _ensure_column(conn, "documents", "reviewed_at", "TEXT DEFAULT ''")

    for col, defn in [
        ("owner_id", "INTEGER"),
        ("address", "TEXT DEFAULT ''"),
        ("phone", "TEXT DEFAULT ''"),
        ("amenities", "TEXT DEFAULT ''"),
        ("sharing_type", "TEXT DEFAULT ''"),
        ("timings", "TEXT DEFAULT ''"),
        ("image_url", "TEXT DEFAULT ''"),
        ("status", "TEXT DEFAULT 'active'"),
        ("moderation_status", "TEXT DEFAULT 'approved'"),
        ("views", "INTEGER DEFAULT 0"),
        ("created_at", "TEXT"),
        ("updated_at", "TEXT DEFAULT ''"),
    ]:
        _ensure_column(conn, "listings", col, defn)

    # Normalize roles & legacy verification statuses safely
    conn.execute("UPDATE users SET role='user' WHERE role='bachelor' OR role IS NULL OR role=''")
    conn.execute("UPDATE users SET account_status='active' WHERE account_status IS NULL OR account_status=''")
    conn.execute("UPDATE listings SET moderation_status='approved' WHERE moderation_status IS NULL OR moderation_status=''")

    if added_email_ver:
        conn.execute("UPDATE users SET email_verified = COALESCE(otp_verified, 0)")
    if added_doc_stat:
        conn.execute(
            """UPDATE users
               SET document_status = CASE
                   WHEN verification_status = 'verified' THEN 'approved'
                   WHEN verification_status = 'rejected' THEN 'rejected'
                   WHEN verification_status = 'pending_review' THEN 'pending_review'
                   ELSE 'not_submitted'
               END"""
        )
        conn.execute(
            "UPDATE users SET doc_submitted_at = COALESCE(created_at, ''), doc_reviewed_at = COALESCE(created_at, '') WHERE document_status = 'approved' AND (doc_submitted_at IS NULL OR doc_submitted_at = '')"
        )
        conn.execute("UPDATE documents SET status = 'approved' WHERE status = 'verified'")

    # Indexes
    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_users_role_doc ON users(role, document_status);
        CREATE INDEX IF NOT EXISTS idx_users_account ON users(account_status);
        CREATE INDEX IF NOT EXISTS idx_otp_lookup ON otp_codes(email, purpose, id DESC);
        CREATE INDEX IF NOT EXISTS idx_docs_user ON documents(user_id, id DESC);
        CREATE INDEX IF NOT EXISTS idx_listings_cat_area ON listings(cat, area, status);
        CREATE INDEX IF NOT EXISTS idx_listings_owner ON listings(owner_id);
        CREATE INDEX IF NOT EXISTS idx_enquiries_listing ON enquiries(listing_id);
        CREATE INDEX IF NOT EXISTS idx_enquiries_owner ON enquiries(owner_id);
        CREATE INDEX IF NOT EXISTS idx_enquiries_user ON enquiries(bachelor_id);
        CREATE INDEX IF NOT EXISTS idx_reviews_listing ON reviews(listing_id);
        CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read);
        CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status, id DESC);
        """
    )

    # Seed listings if empty
    if not conn.execute("SELECT 1 FROM listings LIMIT 1").fetchone():
        conn.executemany(
            "INSERT INTO listings(cat,name,area,price,unit,rating,info,lat,lng,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            [(*row, now_iso()) for row in LISTINGS],
        )

    # Ensure demo owner exists and owns Katraj sample properties if no owner exists
    if not conn.execute("SELECT 1 FROM users WHERE role='owner' LIMIT 1").fetchone():
        now = now_iso()
        conn.execute(
            """INSERT INTO users(name,email,password,role,phone,verification_status,otp_verified,email_verified,document_status,doc_submitted_at,doc_reviewed_at,account_status,shop_name,address,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                "Rahul Sharma",
                "owner@settlein.com",
                generate_password_hash("Owner@123"),
                "owner",
                "+91 98765 43210",
                "verified",
                1,
                1,
                "approved",
                now,
                now,
                "active",
                "Sai PG & Mess",
                "Katraj, Pune",
                now,
            ),
        )
        owner_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "UPDATE listings SET owner_id=?, views=350, phone='+91 98765 43210' WHERE area='Katraj' AND cat IN ('pg','mess')",
            (owner_id,),
        )

    conn.commit()
    conn.close()
