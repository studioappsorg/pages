from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from studioapps.pages.api import auth as auth_api
from studioapps.pages.app import create_app
from studioapps.pages.config import Settings

STARTERS = Path(__file__).parent / "fixtures" / "starters"

OWNER = {"email": "owner@example.com", "name": "Olive Owner", "password": "correct horse battery"}


@pytest.fixture(autouse=True)
def _quick_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sign-in page's second step isn't taken sooner than a person could type; tests are quicker."""
    monkeypatch.setattr(auth_api, "STEP_MIN_SECONDS", 0.0)


def login(client: TestClient, email: str, password: str, *, remember: bool = True) -> Response:
    """Sign in as the page does: the email, then the password with the first step's token."""
    started = client.post("/api/v1/auth/login/start", json={"email": email})
    assert started.status_code == 200, started.text
    body = {"email": email, "password": password, "token": started.json()["token"], "remember": remember}
    return client.post("/api/v1/auth/login", json=body)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    # A stand-in for the built web app, so the tests don't depend on `npm run build`.
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><html><body><div id=app></div></body></html>")
    # The tests' own copy of the starters (the 0.2 Product site, three pages), so they don't change
    # whenever the real starters do. test_starters.py checks the real ones.
    return Settings(data_dir=tmp_path / "data", web_dir=web, starters_dir=STARTERS)


@pytest.fixture
def anon(settings: Settings) -> Iterator[TestClient]:
    """A client nobody has signed in with."""
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def client(anon: TestClient) -> TestClient:
    """Signed in as the owner, sending the CSRF token on every request."""
    r = anon.post("/api/v1/auth/setup", json=OWNER)
    assert r.status_code == 200, r.text
    anon.headers["X-CSRF-Token"] = r.json()["csrf"]
    return anon


@pytest.fixture
def site_id(client: TestClient) -> str:
    sites = client.get("/api/v1/sites").json()
    assert len(sites) == 1
    return str(sites[0]["id"])


def sign_in_as(
    client: TestClient, settings: Settings, role: str | None, site_id: str | None = None, email: str = "ed@example.com"
) -> str:
    """Signs the client in as a new user, given `role` on the site (none: not given the site)."""
    import sqlite3

    from studioapps.pages import auth

    conn = sqlite3.connect(settings.main_database)
    conn.row_factory = sqlite3.Row
    user_id = auth.create_user(conn, email, email.split("@")[0].title(), "a long password!", "user")
    if role and site_id:
        conn.execute(
            "INSERT INTO site_members (site_id, user_id, role, added_at) VALUES (?, ?, ?, '2026-12-01')",
            (site_id, user_id, role),
        )
    conn.commit()
    conn.close()
    client.cookies.clear()
    r = login(client, email, "a long password!")
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    return user_id
