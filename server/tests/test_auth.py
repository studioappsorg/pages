from fastapi.testclient import TestClient

from tests.conftest import OWNER


def test_setup_once_then_closed(anon: TestClient) -> None:
    assert anon.get("/api/v1/auth/status").json() == {"needs_setup": True}
    assert anon.post("/api/v1/auth/setup", json=OWNER | {"password": "short"}).status_code == 422
    assert anon.post("/api/v1/auth/setup", json=OWNER | {"email": "nope"}).status_code == 422
    r = anon.post("/api/v1/auth/setup", json=OWNER)
    assert r.status_code == 200 and r.json()["user"]["role"] == "owner"
    assert anon.get("/api/v1/auth/status").json() == {"needs_setup": False}
    again = anon.post("/api/v1/auth/setup", json=OWNER | {"email": "other@example.com"})
    assert again.status_code == 409


def test_everything_needs_signing_in(anon: TestClient) -> None:
    assert anon.get("/api/v1/health").status_code == 200
    for path in ("/api/v1/sites", "/api/v1/components", "/api/v1/auth/me"):
        r = anon.get(path)
        assert r.status_code == 401 and r.headers["content-type"] == "application/problem+json"
    sid = "site_abcdefghijkl"
    assert anon.get(f"/site/{sid}/").status_code == 401


def test_login_logout_and_session_cookie(anon: TestClient) -> None:
    anon.post("/api/v1/auth/setup", json=OWNER)
    anon.cookies.clear()
    bad = anon.post("/api/v1/auth/login", json={"email": OWNER["email"], "password": "wrong password!"})
    assert bad.status_code == 401
    r = anon.post("/api/v1/auth/login", json={"email": OWNER["email"].upper(), "password": OWNER["password"]})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    me = anon.get("/api/v1/auth/me").json()
    assert me["user"]["email"] == OWNER["email"] and me["csrf"] == r.json()["csrf"]
    assert anon.post("/api/v1/auth/logout").status_code == 403  # no CSRF token
    assert anon.post("/api/v1/auth/logout", headers={"X-CSRF-Token": me["csrf"]}).status_code == 204
    assert anon.get("/api/v1/auth/me").status_code == 401


def test_changes_need_the_csrf_token(client: TestClient, site_id: str) -> None:
    token = client.headers.pop("X-CSRF-Token")
    r = client.post(f"/api/v1/sites/{site_id}/pages", json={"title": "Sneaky"})
    assert r.status_code == 403
    r = client.post(f"/api/v1/sites/{site_id}/pages", json={"title": "Fine"}, headers={"X-CSRF-Token": token})
    assert r.status_code == 201


def test_login_is_throttled(anon: TestClient) -> None:
    anon.post("/api/v1/auth/setup", json=OWNER)
    for _ in range(10):
        anon.post("/api/v1/auth/login", json={"email": OWNER["email"], "password": "wrong password!"})
    r = anon.post("/api/v1/auth/login", json={"email": OWNER["email"], "password": OWNER["password"]})
    assert r.status_code == 429


def test_database_keeps_only_hashes(client: TestClient, settings: object) -> None:
    import sqlite3

    from studioapps.pages.config import Settings

    assert isinstance(settings, Settings)
    conn = sqlite3.connect(settings.main_database)
    (password_hash,) = conn.execute("SELECT password_hash FROM users").fetchone()
    (token_hash,) = conn.execute("SELECT token_hash FROM sessions").fetchone()
    assert password_hash.startswith("scrypt$") and OWNER["password"] not in password_hash
    assert token_hash not in str(client.cookies.get("ps_session"))
