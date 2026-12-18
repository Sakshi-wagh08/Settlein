import io
import os
import sys
import pytest
from PIL import Image
from werkzeug.security import generate_password_hash

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as settlein_app
from db import get_connection, init_schema, seed_reference_data


@pytest.fixture()
def test_app(tmp_path):
    db_path = str(tmp_path / "test_settlein.db")
    priv_dir = str(tmp_path / "private_uploads")
    pub_dir = str(tmp_path / "public_media")
    os.makedirs(priv_dir, exist_ok=True)
    os.makedirs(pub_dir, exist_ok=True)

    settlein_app.app.config.update({
        "TESTING": True,
        "DB_PATH": db_path,
        "PRIVATE_UPLOAD_DIR": priv_dir,
        "PUBLIC_MEDIA_DIR": pub_dir,
        "SECRET_KEY": "test-secret-key",
    })
    settlein_app.app.secret_key = "test-secret-key"

    conn = get_connection(db_path)
    init_schema(conn)
    seed_reference_data(conn)
    conn.close()

    yield settlein_app.app


@pytest.fixture()
def client(test_app):
    return test_app.test_client()


@pytest.fixture()
def db_conn(test_app):
    conn = get_connection(test_app.config["DB_PATH"])
    yield conn
    conn.close()


def make_png_bytes(width=32, height=32) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=(30, 120, 200))
    img.save(buf, format="PNG")
    # Pad to exceed MIN_FILE_BYTES (200)
    data = buf.getvalue()
    if len(data) < 250:
        data += b"\x00" * (250 - len(data))
    return data


def make_jpg_bytes(width=32, height=32) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=(200, 80, 40))
    img.save(buf, format="JPEG")
    data = buf.getvalue()
    if len(data) < 250:
        data += b"\x00" * (250 - len(data))
    return data


def make_pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + b"0" * 200


@pytest.fixture()
def seed_users(db_conn):
    users = [
        ("Bachelor One", "bach@test.com", "Pass@1234", "bachelor", "verified"),
        ("Pending Owner", "pend@test.com", "Pass@1234", "owner", "pending"),
        ("Verified Owner", "ver@test.com", "Pass@1234", "owner", "verified"),
        ("Admin User", "admin@test.com", "Admin@1234", "admin", "verified"),
    ]
    ids = {}
    for name, email, pw, role, vstatus in users:
        cur = db_conn.execute(
            """INSERT INTO users(name, email, password, role, verification_status, otp_verified)
               VALUES (?, ?, ?, ?, ?, 1)""",
            (name, email, generate_password_hash(pw), role, vstatus),
        )
        uid = cur.lastrowid
        ids[role if role != "owner" else vstatus + "_owner"] = uid
        if role == "owner":
            db_conn.execute(
                "INSERT INTO owner_profiles(user_id, business_name, verification_status) VALUES (?, ?, ?)",
                (uid, f"{name} Biz", vstatus),
            )
            db_conn.execute(
                "INSERT INTO owner_verification_applications(owner_id, status) VALUES (?, ?)",
                (uid, vstatus),
            )
    db_conn.commit()
    return ids
