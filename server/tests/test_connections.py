import dataclasses
import http.server
import json
import sqlite3
import sys
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient

from publishstudio import auth, connections, refresh
from publishstudio.app import create_app
from publishstudio.config import Settings

ROOT = Path(__file__).resolve().parents[2]


class _Api(http.server.BaseHTTPRequestHandler):
    """A small API: records what it's asked, answers by path."""

    seen: ClassVar[list[dict[str, Any]]] = []

    def log_message(self, *args: Any) -> None:
        pass

    def _answer(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        _Api.seen.append({"path": self.path, "method": self.command, "headers": {k.lower(): v for k, v in self.headers.items()},
                          "body": self.rfile.read(length).decode() if length else ""})  # fmt: skip
        path = self.path.split("?")[0]
        if path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data")
            self.end_headers()
            return
        if path == "/html":
            body, ctype = b"<html>hi</html>", "text/html"
        elif path == "/echo":
            body, ctype = (
                json.dumps({"you_sent": self.headers.get("X-API-Key"), "q": self.path}).encode(),
                "application/json",
            )
        else:
            body = json.dumps({"items": [{"name": "Ana", "role": "Design", "url": "https://ana.example", "n": 2.5},
                                         {"name": "Ben", "role": "Code", "url": "javascript:alert(1)", "n": 3}],
                               "path": self.path}).encode()  # fmt: skip
            ctype = "application/json; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = _answer
    do_POST = _answer


@pytest.fixture
def api_url() -> Iterator[str]:
    _Api.seen = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def _connect(client: TestClient, site_id: str, base: str, **extra: Any) -> dict[str, Any]:
    value = {"name": "people", "baseUrl": base, "auth": "header", "authName": "X-API-Key", "key": "s3cret-key",
             "paths": ["/people", "/echo", "/redirect", "/html", "/teams/*"], "cacheSeconds": 0, "perMinute": 100} | extra  # fmt: skip
    r = client.post(f"/api/v1/sites/{site_id}/connections", json={"value": value})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


# --------------------------------------------------------------------------- storing


def test_connections_keep_their_key_secret(client: TestClient, settings: Settings, site_id: str, api_url: str) -> None:
    made = _connect(client, site_id, api_url)
    assert made["hasKey"] is True and "key" not in made and "s3cret" not in json.dumps(made)
    listed = client.get(f"/api/v1/sites/{site_id}/connections").json()
    assert "s3cret" not in json.dumps(listed) and listed["connections"][0]["name"] == "people"
    raw = (settings.sites_dir / site_id / "site.db").read_bytes()
    assert b"s3cret-key" not in raw  # encrypted at rest
    assert (settings.data_dir / "secret.key").stat().st_mode & 0o777 == 0o600
    # Changing it without a key keeps the key.
    r = client.put(f"/api/v1/sites/{site_id}/connections/people", json={"value": made | {"perMinute": 5}})
    assert r.json()["hasKey"] is True and r.json()["perMinute"] == 5
    for bad, why in [({"name": "Bad Name"}, "short lowercase word"), ({"baseUrl": "ftp://x"}, "https://"),
                     ({"paths": ["../etc"]}, "List the paths"), ({"auth": "header", "authName": "bad header!"}, "header"),
                     ({"baseUrl": "https://x.example/?a=1"}, "can't have ?")]:  # fmt: skip
        r = client.post(f"/api/v1/sites/{site_id}/connections", json={"value": made | {"name": "other"} | bad})
        assert r.status_code == 409 and why in r.text, (bad, r.text)
    assert client.delete(f"/api/v1/sites/{site_id}/connections/people").status_code == 204
    assert client.get(f"/api/v1/sites/{site_id}/connections").json()["connections"] == []


def test_only_owners_manage_connections(client: TestClient, settings: Settings, site_id: str, api_url: str) -> None:
    _connect(client, site_id, api_url)
    conn = sqlite3.connect(settings.main_database)
    conn.row_factory = sqlite3.Row
    auth.create_user(conn, "ed@example.com", "Ed", "editor password!", "user")
    conn.commit()
    client.cookies.clear()
    r = client.post("/api/v1/auth/login", json={"email": "ed@example.com", "password": "editor password!"})
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    assert client.post(f"/api/v1/sites/{site_id}/connections", json={"value": {}}).status_code == 403
    assert client.delete(f"/api/v1/sites/{site_id}/connections/people").status_code == 403
    assert client.post(f"/api/v1/sites/{site_id}/connections/people/try", json={"path": "/people"}).status_code == 403
    # Editors' pages can still use it (in the preview).
    assert client.get(f"/site/{site_id}/_ps/api/people/people").status_code == 200


# --------------------------------------------------------------------------- calling


def test_calls_are_checked_and_carry_the_key(client: TestClient, site_id: str, api_url: str) -> None:
    _connect(client, site_id, api_url)
    proxy = f"/site/{site_id}/_ps/api/people"
    r = client.get(f"{proxy}/people?team=a&b=2")
    assert r.status_code == 200 and r.json()["items"][0]["name"] == "Ana" and r.headers["cache-control"] == "no-store"
    assert _Api.seen[-1]["headers"]["x-api-key"] == "s3cret-key" and _Api.seen[-1]["path"] == "/people?team=a&b=2"
    assert client.get(f"{proxy}/teams/blue").status_code == 200  # * stands for one part
    # Echoed keys never reach the page.
    assert "s3cret" not in client.get(f"{proxy}/echo").text and "[key]" in client.get(f"{proxy}/echo").text
    refused = {
        f"{proxy}/secret": 403, f"{proxy}/teams/blue/members": 403, f"{proxy}/teams/%2e%2e/people": 400,
        f"/site/{site_id}/_ps/api/nobody/people": 404, f"{proxy}/redirect": 502, f"{proxy}/html": 502,
    }  # fmt: skip
    for url, status in refused.items():
        got = client.get(url)
        assert got.status_code == status and "error" in got.json(), (url, got.status_code, got.text)
    assert client.post(f"{proxy}/people", json={"a": 1}).status_code == 405  # GET only, unless allowed
    assert not any(s["path"].startswith("/latest") for s in _Api.seen)  # the redirect wasn't followed


def test_other_ways_to_send_the_key_cache_and_limits(
    client: TestClient, settings: Settings, site_id: str, api_url: str
) -> None:
    _connect(
        client,
        site_id,
        api_url,
        auth="query",
        authName="api_key",
        cacheSeconds=60,
        perMinute=3,
        methods=["GET", "POST"],
    )
    proxy = f"/site/{site_id}/_ps/api/people"
    client.get(f"{proxy}/people?api_key=attempt")
    assert _Api.seen[-1]["path"] == "/people?api_key=s3cret-key"  # the page can't choose the key
    before = len(_Api.seen)
    client.get(f"{proxy}/people?api_key=attempt")
    assert len(_Api.seen) == before  # answered from the cache
    assert client.post(f"{proxy}/people", json={"x": 1}).status_code == 200 and json.loads(_Api.seen[-1]["body"]) == {
        "x": 1
    }
    assert client.get(f"{proxy}/people").status_code == 429  # three calls a minute
    with sqlite3.connect(settings.sites_dir / site_id / "site.db") as conn:
        conn.row_factory = sqlite3.Row
        client.put(f"/api/v1/sites/{site_id}/connections/people", json={"value": {
            "name": "people", "baseUrl": api_url, "auth": "bearer", "key": "tok", "paths": ["/people"], "perMinute": 100}})  # fmt: skip
        connections.call(conn, settings.data_dir, "other-site", "people", "/people")
        assert _Api.seen[-1]["headers"]["authorization"] == "Bearer tok"
        # With StudioHub (other people's sites on the same server), private addresses are off limits.
        with pytest.raises(connections.CallError, match="private addresses"):
            connections.call(conn, settings.data_dir, "x", "people", "/people", private_ok=False)


def test_trying_a_connection(client: TestClient, site_id: str, api_url: str) -> None:
    _connect(client, site_id, api_url)
    tried = client.post(f"/api/v1/sites/{site_id}/connections/people/try", json={"path": "/people"}).json()
    assert tried["ok"] is True and '"Ana"' in tried["body"]
    assert (
        client.post(f"/api/v1/sites/{site_id}/connections/people/try", json={"path": "/nope"}).json()["status"] == 403
    )


def test_published_sites_call_connections_on_their_own_domain(settings: Settings, api_url: str) -> None:
    from conftest import OWNER

    edge = dataclasses.replace(
        settings, edge=True, server_ips=("203.0.113.10",), base_url="https://publish.example.com"
    )
    with TestClient(create_app(edge)) as owner:
        owner.headers["X-CSRF-Token"] = owner.post("/api/v1/auth/setup", json=OWNER).json()["csrf"]
        site = owner.get("/api/v1/sites").json()[0]["id"]
        owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "lumen.example"})
        _connect(owner, site, api_url)
        owner.post(f"/api/v1/sites/{site}/publish")
        visitor = TestClient(owner.app)
        host = {"Host": "lumen.example"}
        r = visitor.get("/_ps/api/people/people", headers=host)
        assert r.status_code == 200 and r.json()["items"][1]["name"] == "Ben"
        assert visitor.get("/_ps/api/people/secret", headers=host).status_code == 403
        assert visitor.get("/api/v1/sites", headers=host).status_code == 404  # still nothing else of the app


# --------------------------------------------------------------------------- in pages


def test_the_runner_offers_api_and_fetch(client: TestClient, site_id: str) -> None:
    runner = client.get(f"/site/{site_id}/_ps/ps.js").text
    assert (
        "api: function (name, path, params, options)" in runner and "_ps/api/" in runner and "fetch: function" in runner
    )


def test_a_section_filled_from_an_api(client: TestClient, settings: Settings, site_id: str, api_url: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    home = next(p["id"] for p in client.get(f"{api}/pages").json() if p["slug"] == "/")
    section = client.post(
        f"{api}/pages/{home}/sections", json={"component": "core/api-list", "values": {"heading": "People"}}
    ).json()
    html = client.get(f"{api}/preview/{home}").text
    assert "Choose a connection (Settings → Connections)" in html  # explained in the preview
    _connect(client, site_id, api_url)
    spec = {"connection": "people", "path": "/people", "query": "on={today}", "items": "items", "title": "{name}",
            "meta": "{role} · {n}", "link": "{url}", "text": "", "image": "", "limit": "5"}  # fmt: skip
    client.patch(f"{api}/sections/{section['id']}", json={"values": {"heading": "People", "data": spec}})
    html = client.get(f"{api}/preview/{home}").text
    assert '<h3 class="apil__title"><a href="https://ana.example">Ana</a></h3>' in html
    assert (
        '<p class="apil__meta">Design · 2.5</p>' in html and '<h3 class="apil__title">Ben</h3>' in html
    )  # unsafe link dropped
    assert f"/people?on={datetime.now(UTC).date().isoformat()}" in _Api.seen[-1]["path"]
    client.post(f"{api}/publish")
    page = (settings.sites_dir / site_id / "public" / "index.html").read_text()
    assert "Ana" in page and "Ben" in page and "s3cret" not in page and 'class="apil__note"' not in page
    # A failing API: a note in the preview, nothing on the published page.
    client.patch(f"{api}/sections/{section['id']}", json={"values": {"data": spec | {"path": "/secret"}}})
    assert "people: people doesn&#x27;t allow /secret." in client.get(f"{api}/preview/{home}").text
    client.post(f"{api}/publish")
    page = (settings.sites_dir / site_id / "public" / "index.html").read_text()
    assert 'class="apil__note"' not in page and "doesn" not in page


def test_options_and_the_preview_policy(client: TestClient, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    r = client.put(
        f"{api}/connections-options", json={"value": {"fetchOrigins": ["https://API.example.com/"], "refresh": "daily"}}
    )
    assert r.json() == {"fetchOrigins": ["https://api.example.com"], "refresh": "daily"}
    home = next(p["id"] for p in client.get(f"{api}/pages").json() if p["slug"] == "/")
    csp = client.get(f"{api}/preview/{home}").headers["content-security-policy"]
    assert "connect-src 'self' https://api.example.com" in csp
    assert (
        client.put(f"{api}/connections-options", json={"value": {"fetchOrigins": ["http://x.example"]}}).status_code
        == 422
    )
    assert client.put(f"{api}/connections-options", json={"value": {"refresh": "weekly"}}).status_code == 422


def test_scheduled_refresh(client: TestClient, settings: Settings, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    assert refresh.due_sites(settings) == []  # never published, nothing set
    client.post(f"{api}/publish")
    client.put(f"{api}/connections-options", json={"value": {"refresh": "hourly"}})
    assert refresh.due_sites(settings) == []  # just published
    assert refresh.due_sites(settings, datetime.now(UTC) + timedelta(minutes=61)) == [site_id]
    client.put(f"{api}/connections-options", json={"value": {"refresh": "daily"}})
    assert refresh.due_sites(settings, datetime.now(UTC) + timedelta(hours=2)) == []
    assert refresh.due_sites(settings, datetime.now(UTC) + timedelta(hours=25)) == [site_id]


# --------------------------------------------------------------------------- the worked example


def test_the_ephemeris_stand_in(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "examples" / "ephemeris-standin"))
    from server import create_app as standin  # type: ignore[import-not-found]
    from server import positions

    with TestClient(standin("demo-key")) as c:
        assert c.get("/v1/positions").status_code == 401
        got = c.get("/v1/positions", params={"date": "2026-12-01"}, headers={"X-API-Key": "demo-key"}).json()
    sun = next(b for b in got["bodies"] if b["name"] == "Sun")
    assert got["date"] == "2026-12-01" and sun["sign"] == "Sagittarius" and 8 < sun["degree"] < 10
    assert [b["name"] for b in positions(datetime(2026, 12, 1, tzinfo=UTC))][:3] == ["Sun", "Moon", "Mercury"]


def test_the_sky_today_pack_follows_the_rules(client: TestClient) -> None:
    import io
    import zipfile

    folder = ROOT / "examples" / "packs" / "sky-today"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for f in folder.rglob("*"):
            if f.is_file():
                zf.write(f, f.relative_to(folder).as_posix())
    review = client.post("/api/v1/packs/upload", files={"file": ("sky.zip", buf.getvalue(), "application/zip")}).json()
    assert review["report"]["removed"] == [] and review["report"]["errors"] == []
    assert [s["layout"] for s in review["scripts"]] == ["sky/wheel"] and "ps.api(" in review["scripts"][0]["script"]
