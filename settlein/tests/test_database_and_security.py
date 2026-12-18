import sqlite3
import pytest


def test_unique_email_and_fk_constraints(db_conn):
    db_conn.execute(
        "INSERT INTO users(name, email, password, role) VALUES ('A', 'dup@test.com', 'hash', 'bachelor')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            "INSERT INTO users(name, email, password, role) VALUES ('B', 'dup@test.com', 'hash', 'bachelor')"
        )

    # Foreign key constraint on uploaded_files (non-existent user_id)
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            """INSERT INTO uploaded_files(user_id, category, original_filename, stored_filename, storage_path, mime_type, file_size, sha256)
               VALUES (999999, 'college_id', 'a.png', 'b.png', '/tmp/b.png', 'image/png', 300, 'abc')"""
        )


def test_sql_injection_resilience_on_login(client, seed_users):
    r = client.post(
        "/api/auth/login",
        json={"email": "' OR '1'='1", "password": "' OR '1'='1"},
    )
    assert r.status_code in (400, 401)
