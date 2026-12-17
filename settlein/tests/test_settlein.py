import os
import re
import shutil
import sqlite3
import tempfile
import time
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image

import app as settlein_app
from create_admin import create_or_promote_admin
from db import init_db


class DummySMTP:
    """Captures outgoing SMTP emails in memory during tests without leaking OTPs in app code."""

    sent_messages = []

    def __init__(self, host, port, timeout=12):
        self.host = host
        self.port = port

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def ehlo(self):
        pass

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        DummySMTP.sent_messages.append({"to": msg["To"], "subject": msg["Subject"], "body": msg.get_content()})


def extract_last_otp(email_addr: str) -> str:
    for m in reversed(DummySMTP.sent_messages):
        if m["to"].lower() == email_addr.lower():
            match = re.search(r"\b(\d{6})\b", m["body"])
            if match:
                return match.group(1)
    raise AssertionError(f"No OTP email captured for {email_addr}")


def make_png_bytes(width=160, height=120) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(37, 99, 235)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    DummySMTP.sent_messages.clear()
    db_file = tmp_path / "test_settlein.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()

    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "noreply@settlein.test")
    monkeypatch.setenv("SMTP_PASS", "test-pass")
    monkeypatch.setenv("SMTP_FROM", "noreply@settlein.test")
    monkeypatch.setenv("OTP_EXPIRY_SECONDS", "300")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "60")
    monkeypatch.setenv("OTP_RATE_LIMIT_MAX", "5")
    monkeypatch.setenv("OTP_MAX_ATTEMPTS", "5")

    settlein_app.app.config["TESTING"] = True
    settlein_app.app.config["DB_PATH"] = str(db_file)
    settlein_app.app.config["UPLOAD_DIR"] = str(upload_dir)
    init_db(str(db_file))
    create_or_promote_admin("admin@settlein.test", "Platform Admin", "AdminPass@123", db_path=str(db_file))

    with patch("auth_utils.smtplib.SMTP", DummySMTP):
        with settlein_app.app.test_client() as c:
            yield c, db_file


def register_and_verify(c, name, email, password, role="user"):
    r = c.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "role": role,
        },
    )
    assert r.status_code == 201, r.get_json()
    data = r.get_json()
    assert "otp" not in str(data).lower() or "otp" in data.get("message", "").lower()
    assert "demo_otp" not in data

    code = extract_last_otp(email)
    rv = c.post("/api/auth/verify-email", json={"email": email, "otp_code": code})
    assert rv.status_code == 200, rv.get_json()
    return code


def test_migration_preserves_existing_db(tmp_path):
    src_db = os.path.join(os.path.dirname(os.path.dirname(__file__)), "settlein.db")
    if not os.path.isfile(src_db):
        pytest.skip("No existing settlein.db found")
    copy_db = tmp_path / "copied.db"
    shutil.copy2(src_db, copy_db)
    init_db(str(copy_db))

    conn = sqlite3.connect(str(copy_db))
    conn.row_factory = sqlite3.Row
    roles = {r["email"]: (r["role"], r["email_verified"], r["document_status"]) for r in conn.execute("SELECT email,role,email_verified,document_status FROM users").fetchall()}
    assert roles["owner@settlein.com"] == ("owner", 1, "approved")
    assert roles["sakshi@1234gmail.com"] == ("user", 1, "approved")
    assert conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0] >= 30
    conn.close()


def test_auth_otp_security_and_password_reset(client):
    c, db_file = client

    # Public admin signup must be blocked
    r_adm = c.post(
        "/api/auth/register",
        json={
            "name": "Hacker",
            "email": "hack@settlein.test",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "role": "admin",
        },
    )
    assert r_adm.status_code == 403

    # Register user
    r_reg = c.post(
        "/api/auth/register",
        json={
            "name": "Test Tenant",
            "email": "tenant@example.com",
            "password": "UserPass@123",
            "confirm_password": "UserPass@123",
            "role": "user",
        },
    )
    assert r_reg.status_code == 201
    assert "demo_otp" not in r_reg.get_json()

    # Password and OTP must not be stored plaintext
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    u_row = conn.execute("SELECT * FROM users WHERE email=?", ("tenant@example.com",)).fetchone()
    assert u_row["password"] != "UserPass@123"
    assert u_row["email_verified"] == 0
    otp_code = extract_last_otp("tenant@example.com")
    otp_row = conn.execute("SELECT * FROM otp_codes WHERE email=? ORDER BY id DESC LIMIT 1", ("tenant@example.com",)).fetchone()
    assert otp_row["code_hash"] != otp_code
    conn.close()

    # Unverified user cannot log in
    r_login_unverified = c.post("/api/auth/login", json={"email": "tenant@example.com", "password": "UserPass@123", "role": "user"})
    assert r_login_unverified.status_code == 403
    assert r_login_unverified.get_json()["code"] == "EMAIL_NOT_VERIFIED"

    # Resend OTP immediately should be rate-limited (cooldown)
    r_resend_fast = c.post("/api/auth/resend-otp", json={"email": "tenant@example.com", "purpose": "register"})
    assert r_resend_fast.status_code == 429

    # Wrong OTP increments attempts and fails
    r_wrong = c.post("/api/auth/verify-email", json={"email": "tenant@example.com", "otp_code": "000000"})
    assert r_wrong.status_code == 400

    # Expired OTP handling
    conn = sqlite3.connect(str(db_file))
    conn.execute("UPDATE otp_codes SET expires_at=? WHERE email=?", (int(time.time()) - 10, "tenant@example.com"))
    conn.commit()
    conn.close()
    r_exp = c.post("/api/auth/verify-email", json={"email": "tenant@example.com", "otp_code": otp_code})
    assert r_exp.status_code == 400
    assert "expired" in r_exp.get_json()["error"].lower()

    # Reset cooldown timestamp so resend works and issue fresh OTP
    conn = sqlite3.connect(str(db_file))
    conn.execute("UPDATE otp_codes SET sent_at=? WHERE email=?", (int(time.time()) - 120, "tenant@example.com"))
    conn.commit()
    conn.close()
    r_resend = c.post("/api/auth/resend-otp", json={"email": "tenant@example.com", "purpose": "register"})
    assert r_resend.status_code == 200
    fresh_otp = extract_last_otp("tenant@example.com")
    assert c.post("/api/auth/verify-email", json={"email": "tenant@example.com", "otp_code": fresh_otp}).status_code == 200

    # Login now succeeds
    r_login = c.post("/api/auth/login", json={"email": "tenant@example.com", "password": "UserPass@123", "role": "user"})
    assert r_login.status_code == 200
    assert r_login.get_json()["redirect"] == "home.html"

    # Wrong role login blocked
    r_wrong_role = c.post("/api/auth/login", json={"email": "tenant@example.com", "password": "UserPass@123", "role": "owner"})
    assert r_wrong_role.status_code == 403

    # Forgot password + reset password
    r_forgot = c.post("/api/auth/forgot-password", json={"email": "tenant@example.com"})
    assert r_forgot.status_code == 200
    reset_otp = extract_last_otp("tenant@example.com")
    r_reset = c.post(
        "/api/auth/reset-password",
        json={
            "email": "tenant@example.com",
            "otp_code": reset_otp,
            "new_password": "NewUserPass@456",
            "confirm_password": "NewUserPass@456",
        },
    )
    assert r_reset.status_code == 200
    assert c.post("/api/auth/login", json={"email": "tenant@example.com", "password": "NewUserPass@456", "role": "user"}).status_code == 200


def test_full_role_verification_enquiry_and_rbac_workflow(client):
    c, _ = client

    # 1. Register User & Owner via Email OTP
    register_and_verify(c, "Aarav Deshmukh", "aarav@example.com", "UserPass@123", role="user")
    register_and_verify(c, "Meera Joshi", "meera@example.com", "OwnerPass@123", role="owner")

    # 2. Owner logs in, adds a listing + image, and verifies role protection
    assert c.post("/api/auth/login", json={"email": "meera@example.com", "password": "OwnerPass@123", "role": "owner"}).status_code == 200
    assert c.get("/api/admin/dashboard").status_code == 403

    r_prop = c.post(
        "/api/owner/properties",
        data={
            "cat": "pg",
            "name": "Meera Comfort PG",
            "area": "Kothrud",
            "price": "7200",
            "unit": "month",
            "address": "Near Vanaz Metro",
            "amenities": "WiFi, AC",
            "image": (BytesIO(make_png_bytes()), "pg_room.png"),
        },
        content_type="multipart/form-data",
    )
    assert r_prop.status_code == 201
    prop_id = r_prop.get_json()["id"]
    assert r_prop.get_json()["image_url"].startswith("/api/listing-images/")

    # Different owner (demo owner@settlein.com) cannot edit/delete Meera's listing
    c.post("/api/logout")
    assert c.post("/api/auth/login", json={"email": "owner@settlein.com", "password": "Owner@123", "role": "owner"}).status_code == 200
    assert c.put(f"/api/owner/properties/{prop_id}", json={"name": "Hijacked"}).status_code == 404
    assert c.delete(f"/api/owner/properties/{prop_id}").status_code == 404
    c.post("/api/logout")

    # 3. User logs in (unverified documents): can browse, filter, route-find, save; CANNOT enquire
    assert c.post("/api/auth/login", json={"email": "aarav@example.com", "password": "UserPass@123", "role": "user"}).status_code == 200
    assert c.get("/api/owner/dashboard").status_code == 403
    assert c.get("/api/admin/dashboard").status_code == 403

    r_list = c.get("/api/listings?cat=pg&area=Kothrud&sort=price_asc")
    assert r_list.status_code == 200
    assert any(item["id"] == prop_id for item in r_list.get_json())
    assert c.get("/api/transit/routes?from=Kothrud&to=Viman+Nagar").status_code == 200

    # Blocked from enquiry when unverified
    r_enq_blocked = c.post("/api/enquiries", json={"listing_id": prop_id, "message": "Is room available?"})
    assert r_enq_blocked.status_code == 403
    assert r_enq_blocked.get_json()["code"] == "VERIFICATION_REQUIRED"

    # Invalid file upload rejected
    r_bad_doc = c.post(
        "/api/profile/documents",
        data={"doc_type": "college_id", "file": (BytesIO(b"not-a-real-png"), "fake.png")},
        content_type="multipart/form-data",
    )
    assert r_bad_doc.status_code == 400

    # Valid document upload -> pending_review
    r_good_doc = c.post(
        "/api/profile/documents",
        data={"doc_type": "college_id", "file": (BytesIO(make_png_bytes()), "college_id.png")},
        content_type="multipart/form-data",
    )
    assert r_good_doc.status_code == 201
    doc_id = r_good_doc.get_json()["document"]["id"]
    assert r_good_doc.get_json()["user"]["document_status"] == "pending_review"

    # Cannot modify pending_review submission
    r_dup_doc = c.post(
        "/api/profile/documents",
        data={"doc_type": "aadhaar", "file": (BytesIO(make_png_bytes()), "aadhaar.png")},
        content_type="multipart/form-data",
    )
    assert r_dup_doc.status_code == 403

    # Still blocked from enquiry while pending_review
    assert c.post("/api/enquiries", json={"listing_id": prop_id, "message": "Checking again"}).status_code == 403
    c.post("/api/logout")

    # 4. Admin logs in, inspects document, rejects first, then approves after resubmission
    assert c.post("/api/auth/login", json={"email": "admin@settlein.test", "password": "AdminPass@123", "role": "admin"}).status_code == 200
    assert c.get(f"/api/documents/{doc_id}/file").status_code == 200

    verifs = c.get("/api/admin/verifications?status=pending_review").get_json()
    aarav = next(u for u in verifs if u["email"] == "aarav@example.com")
    assert c.post(f"/api/admin/verifications/{aarav['id']}/reject", json={"reason": "Blurry ID photo"}).status_code == 200
    c.post("/api/logout")

    # User sees rejection and resubmits
    c.post("/api/auth/login", json={"email": "aarav@example.com", "password": "UserPass@123", "role": "user"})
    prof = c.get("/api/profile").get_json()
    assert prof["document_status"] == "rejected"
    assert prof["rejection_reason"] == "Blurry ID photo"
    assert c.post(
        "/api/profile/documents",
        data={"doc_type": "college_id", "file": (BytesIO(make_png_bytes(300, 200)), "clear_id.png")},
        content_type="multipart/form-data",
    ).status_code == 201
    c.post("/api/logout")

    # Admin approves
    c.post("/api/auth/login", json={"email": "admin@settlein.test", "password": "AdminPass@123", "role": "admin"})
    assert c.post(f"/api/admin/verifications/{aarav['id']}/approve").status_code == 200
    c.post("/api/logout")

    # 5. Verified user cannot modify approved docs, CAN send enquiry & report listing
    c.post("/api/auth/login", json={"email": "aarav@example.com", "password": "UserPass@123", "role": "user"})
    assert c.post(
        "/api/profile/documents",
        data={"doc_type": "aadhaar", "file": (BytesIO(make_png_bytes()), "extra.png")},
        content_type="multipart/form-data",
    ).status_code == 403

    r_enq_ok = c.post("/api/enquiries", json={"listing_id": prop_id, "message": "I am verified and want to visit tomorrow."})
    assert r_enq_ok.status_code == 201
    assert c.post(f"/api/listings/{prop_id}/report", json={"reason": "Test report", "details": "Testing admin moderation"}).status_code == 201
    c.post("/api/logout")

    # 6. Owner sees enquiry from verified user and replies
    c.post("/api/auth/login", json={"email": "meera@example.com", "password": "OwnerPass@123", "role": "owner"})
    dash = c.get("/api/owner/dashboard").get_json()
    assert len(dash["enquiries"]) == 1
    enq_id = dash["enquiries"][0]["id"]
    assert c.post(f"/api/owner/enquiries/{enq_id}/reply", json={"reply": "Welcome! Visit at 5 PM."}).status_code == 200
    c.post("/api/logout")

    # 7. Admin resolves report
    c.post("/api/auth/login", json={"email": "admin@settlein.test", "password": "AdminPass@123", "role": "admin"})
    reports = c.get("/api/admin/reports?status=open").get_json()
    assert len(reports) == 1
    assert c.post(f"/api/admin/reports/{reports[0]['id']}/resolve", json={"action": "dismiss"}).status_code == 200


def test_pages_serve_and_have_no_emojis(client):
    c, _ = client
    pages = [
        "/login.html",
        "/home.html",
        "/pg.html",
        "/mess.html",
        "/travel.html",
        "/essentials.html",
        "/places.html",
        "/services.html",
        "/saved.html",
        "/profile.html",
        "/owner.html",
        "/admin.html",
    ]
    emoji_pat = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2300-\u23FF]")
    for p in pages:
        res = c.get(p)
        assert res.status_code == 200, f"{p} failed"
        html = res.get_data(as_text=True)
        assert not emoji_pat.findall(html), f"Emoji found in {p}"
