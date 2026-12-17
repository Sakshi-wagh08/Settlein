"""Secure CLI utility to create or promote a SettleIn Admin account.

Usage:
    python create_admin.py
    python create_admin.py --email admin@settlein.com --name "Platform Admin"
"""
import argparse
import getpass
import os
import sqlite3
import sys

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from auth_utils import email_valid, password_valid
from db import BASE_DIR, get_db_path, init_db, now_iso

load_dotenv(os.path.join(BASE_DIR, ".env"))


def create_or_promote_admin(email: str, name: str, password: str, db_path: str = None):
    email = (email or "").strip().lower()
    name = (name or "").strip()
    if not email_valid(email):
        raise ValueError("Invalid email address.")
    if len(name) < 2:
        raise ValueError("Admin name must be at least 2 characters.")
    ok_pw, pw_err = password_valid(password)
    if not ok_pw:
        raise ValueError(pw_err)

    target_db = db_path or get_db_path()
    init_db(target_db)
    conn = sqlite3.connect(target_db)
    conn.row_factory = sqlite3.Row
    now = now_iso()
    existing = conn.execute("SELECT id, role FROM users WHERE email=?", (email,)).fetchone()
    pw_hash = generate_password_hash(password)

    if existing:
        conn.execute(
            """UPDATE users
               SET name=?, password=?, role='admin', email_verified=1, otp_verified=1,
                   document_status='approved', verification_status='verified',
                   account_status='active', updated_at=?
               WHERE id=?""",
            (name, pw_hash, now, existing["id"]),
        )
        action = "updated and promoted to admin"
    else:
        conn.execute(
            """INSERT INTO users(name,email,password,role,verification_status,otp_verified,email_verified,document_status,doc_submitted_at,doc_reviewed_at,account_status,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (name, email, pw_hash, "admin", "verified", 1, 1, "approved", now, now, "active", now, now),
        )
        action = "created as admin"

    conn.commit()
    conn.close()
    return action


def main():
    parser = argparse.ArgumentParser(description="Create a SettleIn Admin account securely.")
    parser.add_argument("--email", help="Admin email address")
    parser.add_argument("--name", help="Admin full name")
    parser.add_argument("--password", help="Admin password (min 8 chars; omit to prompt securely)")
    args = parser.parse_args()

    email = args.email or os.environ.get("SETTLEIN_ADMIN_EMAIL") or input("Admin Email: ").strip()
    name = args.name or os.environ.get("SETTLEIN_ADMIN_NAME") or input("Admin Full Name: ").strip()
    password = args.password or os.environ.get("SETTLEIN_ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Admin Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm Password: ")
        if password != confirm:
            print("Error: Passwords do not match.", file=sys.stderr)
            sys.exit(1)

    try:
        action = create_or_promote_admin(email, name, password)
        print(f"Success: Account {email.lower()} {action}.")
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
