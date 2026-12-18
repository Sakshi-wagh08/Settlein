import os
import shutil
import sqlite3
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def backup_database(db_path: str) -> str | None:
    """Create a timestamped backup of the SQLite database before migrations."""
    if not os.path.exists(db_path) or os.path.getsize(db_path) == 0:
        return None
    backup_dir = os.path.join(os.path.dirname(db_path), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"settlein_backup_{ts}.db")
    shutil.copy2(db_path, backup_path)
    return backup_path


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str):
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_schema(conn: sqlite3.Connection):
    """Create normalized relational schema (SQLite + PostgreSQL-compatible design)."""
    conn.executescript(
        """
        -- A. Authentication and Users
        CREATE TABLE IF NOT EXISTS user_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            description TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'bachelor' CHECK(role IN ('bachelor', 'owner', 'admin')),
            role_id INTEGER REFERENCES user_roles(id),
            phone TEXT DEFAULT '',
            age INTEGER,
            gender TEXT DEFAULT '',
            id_type TEXT DEFAULT '',
            verification_status TEXT DEFAULT 'pending',
            otp_verified INTEGER DEFAULT 0,
            shop_name TEXT DEFAULT '',
            address TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS user_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            phone TEXT DEFAULT '',
            age INTEGER,
            gender TEXT DEFAULT '',
            bio TEXT DEFAULT '',
            preferred_locality TEXT DEFAULT '',
            college_or_company TEXT DEFAULT '',
            avatar_file_id INTEGER,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS otp_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            purpose TEXT NOT NULL DEFAULT 'register',
            code_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            attempts INTEGER DEFAULT 0,
            verified INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT UNIQUE NOT NULL,
            expires_at INTEGER NOT NULL,
            used INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- B. Owner Verification & Admin
        CREATE TABLE IF NOT EXISTS owner_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            business_name TEXT DEFAULT '',
            business_type TEXT DEFAULT 'pg',
            business_address TEXT DEFAULT '',
            gst_or_reg_no TEXT DEFAULT '',
            verification_status TEXT NOT NULL DEFAULT 'pending'
                CHECK(verification_status IN ('pending', 'under_review', 'verified', 'rejected', 'suspended')),
            verified_at TEXT,
            verified_by INTEGER REFERENCES users(id),
            rejection_reason TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS owner_verification_applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending', 'under_review', 'verified', 'rejected', 'suspended')),
            submitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT,
            reviewed_by INTEGER REFERENCES users(id),
            admin_notes TEXT DEFAULT '',
            rejection_reason TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS verification_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id INTEGER REFERENCES owner_verification_applications(id) ON DELETE SET NULL,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            admin_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            action TEXT NOT NULL,
            previous_status TEXT DEFAULT '',
            new_status TEXT NOT NULL,
            reason_or_notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS admin_audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            action TEXT NOT NULL,
            target_type TEXT DEFAULT '',
            target_id INTEGER,
            details TEXT DEFAULT '',
            ip_address TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- C. Listings & Normalization
        CREATE TABLE IF NOT EXISTS listing_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cat TEXT NOT NULL,
            category_id INTEGER REFERENCES listing_categories(id),
            name TEXT NOT NULL,
            area TEXT NOT NULL,
            price INTEGER DEFAULT 0,
            unit TEXT DEFAULT '',
            rating REAL DEFAULT 4.0,
            info TEXT DEFAULT '',
            lat REAL DEFAULT 18.5204,
            lng REAL DEFAULT 73.8567,
            owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            address TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            amenities TEXT DEFAULT '',
            sharing_type TEXT DEFAULT '',
            gender_preference TEXT DEFAULT 'any',
            furnishing TEXT DEFAULT '',
            food_included INTEGER DEFAULT 0,
            veg_nonveg TEXT DEFAULT 'both',
            timings TEXT DEFAULT '',
            status TEXT DEFAULT 'active' CHECK(status IN ('active', 'pending_verification', 'hidden', 'suspended', 'deleted')),
            views INTEGER DEFAULT 0,
            data_source TEXT DEFAULT 'manual',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS listing_photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            file_id INTEGER,
            public_url TEXT NOT NULL,
            caption TEXT DEFAULT '',
            is_primary INTEGER DEFAULT 0,
            sort_order INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS amenities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            icon TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS listing_amenity_mapping (
            listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            amenity_id INTEGER NOT NULL REFERENCES amenities(id) ON DELETE CASCADE,
            PRIMARY KEY (listing_id, amenity_id)
        );

        CREATE TABLE IF NOT EXISTS listing_locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER UNIQUE NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            formatted_address TEXT DEFAULT '',
            house_number TEXT DEFAULT '',
            road TEXT DEFAULT '',
            suburb TEXT DEFAULT '',
            city TEXT DEFAULT 'Pune',
            district TEXT DEFAULT 'Pune',
            state TEXT DEFAULT 'Maharashtra',
            postcode TEXT DEFAULT '',
            country TEXT DEFAULT 'India',
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            osm_id TEXT DEFAULT '',
            place_category TEXT DEFAULT '',
            geocoding_source TEXT DEFAULT 'manual'
        );

        CREATE TABLE IF NOT EXISTS listing_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER UNIQUE NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            total_beds INTEGER DEFAULT 1,
            available_beds INTEGER DEFAULT 1,
            available_from TEXT DEFAULT '',
            is_available INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS listing_pricing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER UNIQUE NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            monthly_rent INTEGER DEFAULT 0,
            security_deposit INTEGER DEFAULT 0,
            maintenance_fee INTEGER DEFAULT 0,
            currency TEXT DEFAULT 'INR'
        );

        -- D. Location Database & Geocoding Cache
        CREATE TABLE IF NOT EXISTS location_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS geographical_coordinates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lat REAL NOT NULL,
            lng REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS addresses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            formatted_address TEXT NOT NULL,
            house_number TEXT DEFAULT '',
            road TEXT DEFAULT '',
            suburb TEXT DEFAULT '',
            city TEXT DEFAULT 'Pune',
            district TEXT DEFAULT 'Pune',
            state TEXT DEFAULT 'Maharashtra',
            postcode TEXT DEFAULT '',
            country TEXT DEFAULT 'India'
        );

        CREATE TABLE IF NOT EXISTS locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            address_id INTEGER REFERENCES addresses(id) ON DELETE SET NULL,
            coord_id INTEGER REFERENCES geographical_coordinates(id) ON DELETE SET NULL,
            category_id INTEGER REFERENCES location_categories(id) ON DELETE SET NULL,
            osm_id TEXT DEFAULT '',
            geocoding_source TEXT DEFAULT 'manual',
            data_source TEXT DEFAULT 'manual',
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS landmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT DEFAULT 'landmark',
            area TEXT DEFAULT '',
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            osm_id TEXT DEFAULT '',
            data_source TEXT DEFAULT 'curated'
        );

        CREATE TABLE IF NOT EXISTS geocoding_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query_key TEXT UNIQUE NOT NULL,
            query_type TEXT NOT NULL DEFAULT 'forward',
            response_json TEXT NOT NULL,
            source TEXT DEFAULT 'nominatim',
            created_at INTEGER NOT NULL
        );

        -- E. User Activities
        CREATE TABLE IF NOT EXISTS saved (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, listing_id)
        );

        CREATE TABLE IF NOT EXISTS enquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            bachelor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            bachelor_name TEXT NOT NULL,
            bachelor_email TEXT NOT NULL,
            bachelor_phone TEXT DEFAULT '',
            message TEXT NOT NULL,
            move_in_date TEXT DEFAULT '',
            status TEXT DEFAULT 'Pending',
            owner_reply TEXT DEFAULT '',
            replied_at TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS enquiry_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            enquiry_id INTEGER NOT NULL REFERENCES enquiries(id) ON DELETE CASCADE,
            sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            message TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            user_name TEXT NOT NULL,
            rating INTEGER NOT NULL CHECK(rating >= 1 AND rating <= 5),
            comment TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind TEXT DEFAULT 'info',
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS search_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            query_text TEXT NOT NULL,
            filters_json TEXT DEFAULT '{}',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- F. Transit
        CREATE TABLE IF NOT EXISTS transit_lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            color TEXT DEFAULT '#6b21a8',
            mode TEXT DEFAULT 'metro'
        );

        CREATE TABLE IF NOT EXISTS transit_stations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            line_id INTEGER REFERENCES transit_lines(id) ON DELETE CASCADE,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            is_interchange INTEGER DEFAULT 0,
            stop_order INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS bus_routes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            route_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            frequency_mins INTEGER DEFAULT 15
        );

        CREATE TABLE IF NOT EXISTS bus_stops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bus_route_stops (
            route_id INTEGER NOT NULL REFERENCES bus_routes(id) ON DELETE CASCADE,
            stop_id INTEGER NOT NULL REFERENCES bus_stops(id) ON DELETE CASCADE,
            stop_order INTEGER NOT NULL,
            PRIMARY KEY (route_id, stop_id)
        );

        CREATE TABLE IF NOT EXISTS interchange_points (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            modes TEXT DEFAULT 'metro,bus'
        );

        -- G. Secure File Management
        CREATE TABLE IF NOT EXISTS uploaded_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            category TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            stored_filename TEXT NOT NULL,
            storage_path TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            is_encrypted INTEGER DEFAULT 1,
            enc_nonce TEXT DEFAULT '',
            is_public_display INTEGER DEFAULT 0,
            public_url TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending_review'
                CHECK(status IN ('not_uploaded', 'pending_review', 'under_review', 'verified', 'rejected', 'expired')),
            rejection_reason TEXT DEFAULT '',
            reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            reviewed_at TEXT,
            uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS file_metadata (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id INTEGER UNIQUE NOT NULL REFERENCES uploaded_files(id) ON DELETE CASCADE,
            width INTEGER,
            height INTEGER,
            exif_stripped INTEGER DEFAULT 0,
            scan_status TEXT DEFAULT 'skipped'
        );

        CREATE TABLE IF NOT EXISTS document_access_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id INTEGER NOT NULL REFERENCES uploaded_files(id) ON DELETE CASCADE,
            actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            action TEXT NOT NULL,
            ip_address TEXT DEFAULT '',
            details TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- Legacy compatibility table (kept in sync)
        CREATE TABLE IF NOT EXISTS documents (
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
            uploaded_at TEXT
        );

        -- Indexes for performance
        CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
        CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);
        CREATE INDEX IF NOT EXISTS idx_listings_cat_status ON listings(cat, status);
        CREATE INDEX IF NOT EXISTS idx_listings_coords ON listings(lat, lng);
        CREATE INDEX IF NOT EXISTS idx_listings_owner ON listings(owner_id);
        CREATE INDEX IF NOT EXISTS idx_listings_price ON listings(price);
        CREATE INDEX IF NOT EXISTS idx_uploaded_files_user ON uploaded_files(user_id);
        CREATE INDEX IF NOT EXISTS idx_uploaded_files_status ON uploaded_files(status);
        CREATE INDEX IF NOT EXISTS idx_enquiries_owner ON enquiries(owner_id);
        CREATE INDEX IF NOT EXISTS idx_enquiries_bachelor ON enquiries(bachelor_id);
        CREATE INDEX IF NOT EXISTS idx_geocoding_cache_key ON geocoding_cache(query_key);
        CREATE INDEX IF NOT EXISTS idx_owner_apps_status ON owner_verification_applications(status);
        """
    )

    # Ensure backward-compatible columns on existing tables
    for col, defn in [
        ("role_id", "INTEGER"),
        ("is_active", "INTEGER DEFAULT 1"),
        ("updated_at", "TEXT"),
    ]:
        _ensure_column(conn, "users", col, defn)

    for col, defn in [
        ("category_id", "INTEGER"),
        ("gender_preference", "TEXT DEFAULT 'any'"),
        ("furnishing", "TEXT DEFAULT ''"),
        ("food_included", "INTEGER DEFAULT 0"),
        ("veg_nonveg", "TEXT DEFAULT 'both'"),
        ("data_source", "TEXT DEFAULT 'manual'"),
        ("updated_at", "TEXT"),
    ]:
        _ensure_column(conn, "listings", col, defn)

    conn.commit()


def seed_reference_data(conn: sqlite3.Connection):
    """Seed roles, listing categories, and initial amenities idempotently."""
    roles = [
        ("bachelor", "Standard bachelor/relocating user"),
        ("owner", "Property or mess owner"),
        ("admin", "Platform administrator"),
    ]
    for name, desc in roles:
        conn.execute(
            "INSERT OR IGNORE INTO user_roles(name, description) VALUES (?, ?)",
            (name, desc),
        )

    cats = [
        ("pg", "PG & Hostels"),
        ("flat", "Flats & Rooms"),
        ("mess", "Mess & Tiffin"),
        ("essentials", "Essentials"),
        ("places", "Nearby Places"),
        ("services", "Local Services"),
    ]
    for slug, display in cats:
        conn.execute(
            "INSERT OR IGNORE INTO listing_categories(slug, display_name) VALUES (?, ?)",
            (slug, display),
        )

    for amenity in ["WiFi", "AC", "Meals", "Laundry", "Parking", "Security", "Gym", "Power Backup", "Water Purifier"]:
        conn.execute("INSERT OR IGNORE INTO amenities(name) VALUES (?)", (amenity,))

    conn.commit()


def migrate_existing_data(conn: sqlite3.Connection):
    """Safely migrate existing records into the new normalized tables."""
    seed_reference_data(conn)

    # 1. Sync user_profiles and owner_profiles for existing users
    users = conn.execute("SELECT * FROM users").fetchall()
    for u in users:
        role_row = conn.execute(
            "SELECT id FROM user_roles WHERE name=?", (u["role"] or "bachelor",)
        ).fetchone()
        if role_row:
            conn.execute(
                "UPDATE users SET role_id=? WHERE id=? AND role_id IS NULL",
                (role_row["id"], u["id"]),
            )
        conn.execute(
            """INSERT OR IGNORE INTO user_profiles(user_id, phone, age, gender, updated_at)
               VALUES (?, ?, ?, ?, ?)""",
            (u["id"], u["phone"] or "", u["age"], u["gender"] or "", now_iso()),
        )
        if u["role"] == "owner":
            v_status = u["verification_status"] or "pending"
            if v_status not in ("pending", "under_review", "verified", "rejected", "suspended"):
                v_status = "pending"
            conn.execute(
                """INSERT OR IGNORE INTO owner_profiles(user_id, business_name, business_address, verification_status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (u["id"], u["shop_name"] or u["name"], u["address"] or "", v_status, u["created_at"] or now_iso(), now_iso()),
            )
            existing_app = conn.execute(
                "SELECT id FROM owner_verification_applications WHERE owner_id=?",
                (u["id"],),
            ).fetchone()
            if not existing_app:
                conn.execute(
                    """INSERT INTO owner_verification_applications(owner_id, status, submitted_at)
                       VALUES (?, ?, ?)""",
                    (u["id"], v_status, u["created_at"] or now_iso()),
                )

    # 2. Sync listing_locations, listing_pricing, listing_availability for existing listings
    listings = conn.execute("SELECT * FROM listings").fetchall()
    for lst in listings:
        cat_row = conn.execute(
            "SELECT id FROM listing_categories WHERE slug=?", (lst["cat"],)
        ).fetchone()
        if cat_row:
            conn.execute(
                "UPDATE listings SET category_id=? WHERE id=? AND category_id IS NULL",
                (cat_row["id"], lst["id"]),
            )
        conn.execute(
            """INSERT OR IGNORE INTO listing_locations(listing_id, formatted_address, suburb, lat, lng, geocoding_source)
               VALUES (?, ?, ?, ?, ?, 'legacy')""",
            (lst["id"], lst["address"] or lst["area"], lst["area"], lst["lat"], lst["lng"]),
        )
        conn.execute(
            """INSERT OR IGNORE INTO listing_pricing(listing_id, monthly_rent)
               VALUES (?, ?)""",
            (lst["id"], lst["price"] or 0),
        )
        conn.execute(
            """INSERT OR IGNORE INTO listing_availability(listing_id, is_available)
               VALUES (?, ?)""",
            (lst["id"], 1 if lst["status"] == "active" else 0),
        )

    # 3. Sync legacy documents into uploaded_files if not already present
    docs = conn.execute("SELECT * FROM documents").fetchall()
    for d in docs:
        exists = conn.execute(
            "SELECT id FROM uploaded_files WHERE user_id=? AND sha256=? AND original_filename=?",
            (d["user_id"], d["sha256"], d["original_filename"]),
        ).fetchone()
        if not exists:
            status = d["status"] if d["status"] in ("not_uploaded", "pending_review", "under_review", "verified", "rejected", "expired") else "pending_review"
            conn.execute(
                """INSERT INTO uploaded_files(
                       user_id, category, original_filename, stored_filename, storage_path,
                       mime_type, file_size, sha256, is_encrypted, status, rejection_reason, uploaded_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)""",
                (
                    d["user_id"],
                    d["doc_type"],
                    d["original_filename"],
                    os.path.basename(d["stored_path"]),
                    d["stored_path"],
                    d["mime_type"],
                    d["file_size"],
                    d["sha256"],
                    status,
                    d["verification_note"] or "",
                    d["uploaded_at"] or now_iso(),
                ),
            )

    conn.commit()
