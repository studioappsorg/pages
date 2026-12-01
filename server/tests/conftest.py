from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studioapps.pages.app import create_app
from studioapps.pages.config import Settings

STARTERS = Path(__file__).parent / "fixtures" / "starters"

OWNER = {"email": "owner@example.com", "name": "Olive Owner", "password": "correct horse battery"}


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
