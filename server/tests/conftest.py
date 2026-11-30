from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from publishstudio.app import create_app
from publishstudio.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    # A stand-in for the built web app, so the tests don't depend on `npm run build`.
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><html><body><div id=app></div></body></html>")
    return Settings(data_dir=tmp_path / "data", web_dir=web)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def site_id(client: TestClient) -> str:
    sites = client.get("/api/v1/sites").json()
    assert len(sites) == 1
    return str(sites[0]["id"])
