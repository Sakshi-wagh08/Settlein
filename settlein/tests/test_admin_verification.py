def login_as(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_pending_owner_cannot_publish_until_verified(client, seed_users):
    # Pending owner tries to publish a listing
    login_as(client, "pend@test.com", "Pass@1234")
    r_deny = client.post(
        "/api/owner/properties",
        json={"cat": "pg", "name": "Pending PG", "area": "Kothrud", "price": 7500},
    )
    assert r_deny.status_code == 403

    # Owner cannot approve themselves
    pend_id = seed_users["pending_owner"]
    assert client.post(f"/api/admin/owners/{pend_id}/verify", json={}).status_code == 403

    # Admin approves pending owner
    login_as(client, "admin@test.com", "Admin@1234")
    r_ok = client.post(f"/api/admin/owners/{pend_id}/verify", json={"notes": "All docs valid"})
    assert r_ok.status_code == 200
    assert r_ok.get_json()["new_status"] == "verified"

    # Now owner can publish
    login_as(client, "pend@test.com", "Pass@1234")
    r_pub = client.post(
        "/api/owner/properties",
        json={"cat": "pg", "name": "Verified PG", "area": "Kothrud", "price": 7500},
    )
    assert r_pub.status_code == 200


def test_admin_reject_suspend_and_audit_logs(client, seed_users):
    login_as(client, "admin@test.com", "Admin@1234")
    ver_id = seed_users["verified_owner"]

    # Reject requires reason
    assert client.post(f"/api/admin/owners/{ver_id}/reject", json={}).status_code == 400
    assert client.post(f"/api/admin/owners/{ver_id}/reject", json={"reason": "Blurry ID"}).status_code == 200

    # Reopen
    assert client.post(f"/api/admin/owners/{ver_id}/reopen", json={}).status_code == 200

    # Suspend requires confirm=True
    assert client.post(f"/api/admin/owners/{ver_id}/suspend", json={}).status_code == 400
    assert client.post(f"/api/admin/owners/{ver_id}/suspend", json={"confirm": True}).status_code == 200

    # Audit logs recorded
    logs = client.get("/api/admin/audit-logs").get_json()["logs"]
    assert len(logs) >= 3
