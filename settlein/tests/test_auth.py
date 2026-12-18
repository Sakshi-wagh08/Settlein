def login_as(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_login_success_and_failure(client, seed_users):
    r = login_as(client, "bach@test.com", "Pass@1234")
    assert r.status_code == 200
    assert r.get_json()["user"]["role"] == "bachelor"

    r_bad = login_as(client, "bach@test.com", "WrongPass")
    assert r_bad.status_code == 401


def test_otp_send_and_verify_flow(client, db_conn, capsys):
    r = client.post("/api/otp/send", json={"email": "newuser@test.com", "purpose": "register"})
    assert r.status_code == 200
    data = r.get_json()
    captured = capsys.readouterr().out
    otp = data.get("preview") or data.get("otp_preview") or (captured.strip().split("-> ")[-1] if "-> " in captured else None)
    assert otp and len(otp) == 6

    # Invalid OTP
    r_bad = client.post("/api/otp/verify", json={"email": "newuser@test.com", "code": "000000", "purpose": "register"})
    assert r_bad.status_code == 400

    # Valid OTP
    r_ok = client.post("/api/otp/verify", json={"email": "newuser@test.com", "code": otp, "purpose": "register"})
    assert r_ok.status_code == 200

    # Re-verifying an already verified OTP returns 200 or 400 depending on idempotency
    r_reuse = client.post("/api/otp/verify", json={"email": "newuser@test.com", "code": otp, "purpose": "register"})
    assert r_reuse.status_code in (200, 400)


def test_role_based_access_control(client, seed_users):
    # Unauthenticated cannot access admin
    assert client.get("/api/admin/stats").status_code == 401

    # Bachelor cannot access admin
    login_as(client, "bach@test.com", "Pass@1234")
    assert client.get("/api/admin/stats").status_code == 403

    # Admin can access admin
    login_as(client, "admin@test.com", "Admin@1234")
    assert client.get("/api/admin/stats").status_code == 200
