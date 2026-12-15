from app.models import User
from app.security import hash_password, verify_password
from app.db import SessionLocal
from fincommon.security import create_access_token

from .conftest import auth, login, register


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_password_is_hashed(client):
    register(client)
    with SessionLocal() as db:
        user = db.query(User).filter_by(username="marko").one()
        assert user.password_hash != "lozinka123"
        assert user.password_hash.startswith("$2")
        assert verify_password("lozinka123", user.password_hash)
        assert not verify_password("pogrešna", user.password_hash)


def test_verify_password_handles_garbage_hash():
    assert verify_password("x", "nije-hash") is False
    assert verify_password("abc", hash_password("abc"))


def test_register_validation_and_duplicates(client):
    register(client)
    r = client.post("/auth/register", json={"username": "marko", "password": "lozinka123", "email": "drugi@test.rs"})
    assert r.status_code == 409
    r = client.post("/auth/register", json={"username": "x", "password": "123", "email": "nije-email"})
    assert r.status_code == 422


def test_login_by_username_and_email(client):
    register(client)
    assert login(client)
    r = client.post("/auth/login", json={"username": "marko@test.rs", "password": "lozinka123"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["user"]["username"] == "marko"


def test_login_wrong_password(client):
    register(client)
    r = client.post("/auth/login", json={"username": "marko", "password": "pogrešna"})
    assert r.status_code == 401
    r = client.post("/auth/login", json={"username": "nepostoji", "password": "pogrešna"})
    assert r.status_code == 401


def test_me_requires_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer losiji"}).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401


def test_logout_revokes_session(client):
    register(client)
    token = login(client)
    assert client.get("/auth/validate", headers=auth(token)).status_code == 200
    assert client.post("/auth/logout", headers=auth(token)).status_code == 204
    assert client.get("/auth/validate", headers=auth(token)).status_code == 401
    assert client.get("/auth/me", headers=auth(token)).status_code == 401
    # nova prijava ponovo radi
    token2 = login(client)
    assert client.get("/auth/me", headers=auth(token2)).status_code == 200


def test_token_with_unknown_session_rejected(client):
    register(client)
    token = create_access_token(1, "marko", "user", "nepostojeca-sesija")
    assert client.get("/auth/validate", headers=auth(token)).status_code == 401


def test_update_me(client):
    register(client)
    token = login(client)
    r = client.put("/auth/me", json={"display_name": "Marko M.", "email": "novi@test.rs"}, headers=auth(token))
    assert r.status_code == 200
    assert r.json()["display_name"] == "Marko M." and r.json()["email"] == "novi@test.rs"


def test_update_me_cannot_escalate_role(client):
    register(client)
    token = login(client)
    r = client.put("/auth/me", json={"role": "admin"}, headers=auth(token))
    assert r.status_code == 403


def test_update_me_email_conflict(client):
    register(client)
    register(client, "ana")
    token = login(client)
    r = client.put("/auth/me", json={"email": "ana@test.rs"}, headers=auth(token))
    assert r.status_code == 409


def test_change_password(client):
    register(client)
    token = login(client)
    other = login(client)
    r = client.put("/auth/me/password", json={"current_password": "pogrešna", "new_password": "novalozinka1"},
                   headers=auth(token))
    assert r.status_code == 400
    r = client.put("/auth/me/password", json={"current_password": "lozinka123", "new_password": "novalozinka1"},
                   headers=auth(token))
    assert r.status_code == 204
    # druga sesija je odjavljena, trenutna radi
    assert client.get("/auth/me", headers=auth(other)).status_code == 401
    assert client.get("/auth/me", headers=auth(token)).status_code == 200
    assert login(client, password="novalozinka1")


def test_user_cannot_edit_other_user(client):
    register(client)
    ana = register(client, "ana")
    token = login(client)
    r = client.put(f"/auth/users/{ana['id']}", json={"display_name": "hak"}, headers=auth(token))
    assert r.status_code == 403
    assert client.get("/auth/users", headers=auth(token)).status_code == 403


def test_admin_can_manage_users(client):
    ana = register(client, "ana")
    admin = login(client, "admin", "adminpass123")
    users = client.get("/auth/users", headers=auth(admin)).json()
    assert {u["username"] for u in users} >= {"admin", "ana"}
    r = client.put(f"/auth/users/{ana['id']}", json={"role": "admin", "display_name": "Ana"}, headers=auth(admin))
    assert r.status_code == 200 and r.json()["role"] == "admin"
    assert client.put("/auth/users/9999", json={}, headers=auth(admin)).status_code == 404


def test_user_can_edit_self_via_users_endpoint(client):
    me = register(client)
    token = login(client)
    r = client.put(f"/auth/users/{me['id']}", json={"display_name": "Ja"}, headers=auth(token))
    assert r.status_code == 200 and r.json()["display_name"] == "Ja"
