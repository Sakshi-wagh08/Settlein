import io
from conftest import make_jpg_bytes, make_pdf_bytes, make_png_bytes
from security import decrypt_bytes, encrypt_bytes, safe_join_contained


def login_as(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_valid_uploads_and_encryption(client, seed_users):
    login_as(client, "bach@test.com", "Pass@1234")

    for fname, raw, cat in [
        ("id.png", make_png_bytes(), "college_id"),
        ("photo.jpg", make_jpg_bytes(), "property_photo"),
        ("doc.pdf", make_pdf_bytes(), "identity_doc"),
    ]:
        r = client.post(
            "/api/documents/upload",
            data={"category": cat, "file": (io.BytesIO(raw), fname)},
            content_type="multipart/form-data",
        )
        assert r.status_code == 201, r.get_json()
        fid = r.get_json()["file_id"]

        # Owner of file can download decrypted content
        dl = client.get(f"/api/documents/{fid}/file")
        assert dl.status_code == 200
        assert dl.data == raw


def test_reject_executable_and_corrupted_files(client, seed_users):
    login_as(client, "bach@test.com", "Pass@1234")

    # Executable renamed as .png
    r_exe = client.post(
        "/api/documents/upload",
        data={"category": "college_id", "file": (io.BytesIO(b"MZ" + b"\x00" * 300), "evil.png")},
        content_type="multipart/form-data",
    )
    assert r_exe.status_code == 400

    # Corrupted image
    r_corrupt = client.post(
        "/api/documents/upload",
        data={"category": "college_id", "file": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"bad" * 100), "bad.png")},
        content_type="multipart/form-data",
    )
    assert r_corrupt.status_code == 400


def test_cross_user_document_access_blocked(client, seed_users):
    login_as(client, "bach@test.com", "Pass@1234")
    r = client.post(
        "/api/documents/upload",
        data={"category": "identity_doc", "file": (io.BytesIO(make_pdf_bytes()), "secret.pdf")},
        content_type="multipart/form-data",
    )
    fid = r.get_json()["file_id"]

    # Another user cannot access
    login_as(client, "pend@test.com", "Pass@1234")
    r_forbid = client.get(f"/api/documents/{fid}/file")
    assert r_forbid.status_code == 403

    # Admin can access
    login_as(client, "admin@test.com", "Admin@1234")
    assert client.get(f"/api/documents/{fid}/file").status_code == 200


def test_aes_gcm_roundtrip_and_path_traversal():
    ct, nonce = encrypt_bytes(b"sensitive-aadhaar-data")
    assert ct != b"sensitive-aadhaar-data"
    assert decrypt_bytes(ct, nonce) == b"sensitive-aadhaar-data"

    try:
        safe_join_contained("/tmp/uploads", "../../etc/passwd")
        assert False, "Expected ValueError for path traversal"
    except ValueError:
        pass
