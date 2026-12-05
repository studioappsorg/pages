"""0.8: sites on their own domains, through the server's shared Caddy."""

from __future__ import annotations

import dataclasses
import io
import json
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from studioapps.pages import domains
from studioapps.pages.app import create_app
from studioapps.pages.config import Settings
from studioapps.pages.db import site_database


def _edge_settings(settings: Settings) -> Settings:
    return dataclasses.replace(settings, edge=True, server_ips=("203.0.113.10",), base_url="https://pages.example.com")


@pytest.fixture
def edge(settings: Settings) -> Settings:
    return _edge_settings(settings)


@pytest.fixture
def owner(edge: Settings) -> Iterator[TestClient]:
    from conftest import OWNER

    with TestClient(create_app(edge)) as c:
        r = c.post("/api/v1/auth/setup", json=OWNER)
        c.headers["X-CSRF-Token"] = r.json()["csrf"]
        yield c


def _site(c: TestClient) -> str:
    return str(c.get("/api/v1/sites").json()[0]["id"])


@pytest.mark.parametrize(
    ("typed", "clean"),
    [("Lumen.Example", "lumen.example"), ("https://www.lumen.example/about", "www.lumen.example"),
     ("lumen.example.", "lumen.example"), ("bücher.example", "xn--bcher-kva.example")],
)  # fmt: skip
def test_normalise(typed: str, clean: str) -> None:
    assert domains.normalise(typed) == clean


@pytest.mark.parametrize("bad", ["", "localhost", "203.0.113.1", "-x.example", "a..b", "x.example; rm", "a_b.example"])
def test_normalise_refuses(bad: str) -> None:
    with pytest.raises(domains.Conflict):
        domains.normalise(bad)


def test_setting_a_domain_writes_the_edge_file(owner: TestClient, edge: Settings) -> None:
    site = _site(owner)
    start = owner.get(f"/api/v1/sites/{site}/domain").json()
    assert start["domain"] == "" and start["state"] == "none"

    r = owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "https://Lumen.Example/"})
    assert r.status_code == 200, r.text
    assert r.json() | {"message": ""} == {
        "domain": "lumen.example", "other": "www.lumen.example", "redirectOther": True,
        "state": "pending", "message": "", "serverIps": ["203.0.113.10"],
    }  # fmt: skip
    caddy = (edge.edge_folder / "pages-sites.caddy").read_text()
    assert "lumen.example {\n\timport studio pages\n\treverse_proxy pages-app:8080\n}" in caddy
    assert "www.lumen.example {\n\timport studio pages\n\tredir https://lumen.example{uri} permanent\n}" in caddy

    # The server's hook applied it: live. A later change is pending again until applied.
    sha = __import__("hashlib").sha256((edge.edge_folder / "pages-sites.caddy").read_bytes()).hexdigest()
    (edge.edge_folder / "status.json").write_text(json.dumps({"ok": True, "sha256": sha}))
    assert owner.get(f"/api/v1/sites/{site}/domain").json()["state"] == "live"
    owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "www.lumen.example", "redirectOther": False})
    info = owner.get(f"/api/v1/sites/{site}/domain").json()
    assert info["state"] == "pending" and info["other"] == ""
    caddy = (edge.edge_folder / "pages-sites.caddy").read_text()
    assert "www.lumen.example {" in caddy and "redir" not in caddy
    (edge.edge_folder / "status.json").write_text(json.dumps({"ok": False, "message": "Caddy: bad", "sha256":
        __import__("hashlib").sha256((edge.edge_folder / "pages-sites.caddy").read_bytes()).hexdigest()}))  # fmt: skip
    assert owner.get(f"/api/v1/sites/{site}/domain").json() | {"state": "failed", "message": "Caddy: bad"} == (
        owner.get(f"/api/v1/sites/{site}/domain").json()
    )

    cleared = owner.delete(f"/api/v1/sites/{site}/domain").json()
    assert cleared["domain"] == "" and "reverse_proxy" not in (edge.edge_folder / "pages-sites.caddy").read_text()


def test_domains_are_unique_and_not_the_apps_own(owner: TestClient, edge: Settings) -> None:
    site = _site(owner)
    r = owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "pages.example.com"})
    assert r.status_code == 409 and "Pages' own address" in r.json()["detail"]
    # Another site (another account behind StudioHub) already has it.
    with domains._locked(edge):
        domains._save_registry(
            edge, {"lumen.example": {"folder": "/elsewhere", "site": "s", "other": "www.lumen.example"}}
        )
    for name in ("lumen.example", "www.lumen.example"):
        r = owner.put(f"/api/v1/sites/{site}/domain", json={"domain": name})
        assert r.status_code == 409 and "already used" in r.json()["detail"]


def test_without_the_edge_it_says_so(client: TestClient, site_id: str) -> None:
    info = client.put(f"/api/v1/sites/{site_id}/domain", json={"domain": "lumen.example"}).json()
    assert info["state"] == "local" and "installer" in info["message"]


def test_dns_check(owner: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    site = _site(owner)
    owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "lumen.example"})
    answers = {"lumen.example": ["203.0.113.10"], "www.lumen.example": ["104.16.1.1"]}
    monkeypatch.setattr(domains, "_addresses", lambda name: answers.get(name, []))
    result = owner.post(f"/api/v1/sites/{site}/domain/check").json()
    assert result["ok"] is True
    assert [n["advice"].split(".")[0] for n in result["names"]] == ["Points to this server", "Proxied by Cloudflare"]
    answers["lumen.example"] = ["198.51.100.7"]
    answers.pop("www.lumen.example")
    result = owner.post(f"/api/v1/sites/{site}/domain/check").json()
    assert result["ok"] is False
    assert result["names"][0]["advice"].startswith("Points somewhere else")
    assert result["names"][1]["advice"].startswith("No address yet")


def _publish_with_guide(c: TestClient, site: str) -> str:
    api = f"/api/v1/sites/{site}"
    guides = c.post(f"{api}/collections", json={"preset": "guides"}).json()
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    pdf = c.post(f"{api}/media", files={"file": ("Guide.pdf", buf.getvalue())}).json()
    item = c.post(
        f"{api}/collections/{guides['id']}/items", json={"values": {"title": "Guide", "file": pdf["path"]}}
    ).json()
    c.patch(f"{api}/items/{item['id']}", json={"status": "published", "published_at": "2026-11-01"})
    assert c.post(f"{api}/publish").status_code == 200
    return str(item["id"])


def test_serving_a_site_by_its_domain(owner: TestClient, edge: Settings) -> None:
    site = _site(owner)
    owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "lumen.example"})
    item = _publish_with_guide(owner, site)
    visitor = TestClient(owner.app)
    host = {"Host": "lumen.example"}

    home = visitor.get("/", headers=host)
    assert home.status_code == 200 and "<title>Lumen</title>" in home.text
    assert home.headers["cache-control"] == "no-cache" and home.headers["x-content-type-options"] == "nosniff"
    about = visitor.get("/about", headers=host, follow_redirects=False)
    assert about.status_code == 301 and about.headers["location"] == "/about/"
    assert visitor.get("/about/", headers=host).status_code == 200
    asset = visitor.get("/assets/hero.webp", headers=host)
    assert asset.status_code == 200 and asset.headers["cache-control"] == "public, max-age=86400"

    missing = visitor.get("/nope/", headers=host)
    assert missing.status_code == 404 and "Page not found" in missing.text
    for sneaky in ("/../../pages.db", "/%2e%2e/%2e%2e/pages.db", "/.pages-manifest.json"):
        assert visitor.get(sneaky, headers=host).status_code == 404
    assert visitor.post("/", headers=host).status_code == 405
    # The app itself isn't there: no editor, no API.
    assert visitor.get("/api/v1/sites", headers=host).status_code == 404
    assert visitor.get("/_ps/health", headers=host).json()["status"] == "ok"

    # Downloads are counted, then sent to the file (served sandboxed).
    dl = visitor.get(f"/dl/{item}/", headers=host, follow_redirects=False)
    assert dl.status_code == 302 and dl.headers["location"].startswith("/media/files/")
    pdf = visitor.get(dl.headers["location"], headers=host)
    assert pdf.status_code == 200 and pdf.headers["content-security-policy"] == "sandbox"
    items = owner.get(f"/api/v1/sites/{site}/collections").json()
    assert any(i.get("downloads") == 1 for c in items for i in owner.get(
        f"/api/v1/sites/{site}/collections/{c['id']}/items").json())  # fmt: skip

    # Any other host is the app as usual.
    assert visitor.get("/api/v1/health").status_code == 200


def test_unpublished_site_on_its_domain(owner: TestClient) -> None:
    site = _site(owner)
    owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "lumen.example"})
    r = TestClient(owner.app).get("/", headers={"Host": "lumen.example"})
    assert r.status_code == 404 and "hasn't been published" in r.text


def test_edge_folder_defaults(tmp_path: Path) -> None:
    assert Settings(data_dir=tmp_path).edge_folder == tmp_path / "edge"


def test_visits_are_counted_as_the_site_is_served(
    owner: TestClient, edge: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pages opened and different visitors, day by day, without cookies or keeping addresses; robots,
    files and missing pages aren't counted."""
    from studioapps.pages import visits

    monkeypatch.setattr(visits._pool, "submit", lambda fn: fn())  # count straight away
    site = _site(owner)
    owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "lumen.example"})
    assert owner.post(f"/api/v1/sites/{site}/publish").status_code == 200
    visitor = TestClient(owner.app)
    browser = {"Host": "lumen.example", "User-Agent": "Mozilla/5.0 (Macintosh) Safari/605.1"}
    for path in ("/", "/", "/about/"):
        assert visitor.get(path, headers=browser).status_code == 200
    other = {**browser, "User-Agent": "Mozilla/5.0 (Windows) Firefox/140.0"}
    visitor.get("/", headers=other)
    visitor.get("/", headers={**browser, "User-Agent": "Googlebot/2.1"})
    visitor.get("/assets/hero.webp", headers=browser)
    visitor.get("/nope/", headers=browser)
    visitor.head("/", headers=browser)

    seen = owner.get(f"/api/v1/sites/{site}/visits").json()
    assert seen["week"] == {"views": 4, "visitors": 2} and seen["month"] == seen["week"]
    assert len(seen["days"]) == 30 and seen["days"][-1]["views"] == 4
    assert seen["top"] == [{"path": "/", "views": 3}, {"path": "/about/", "views": 1}]
    conn = sqlite3.connect(site_database(edge, site))
    try:
        stored = " ".join(str(v) for row in conn.execute("SELECT * FROM visit_seen") for v in row)
    finally:
        conn.close()
    assert "testclient" not in stored and "Safari" not in stored  # only hashes

    # Yesterday's hashes and salt go once a new day starts; the counts stay.
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    visits.record(site_database(edge, site), "/", "testclient", browser["User-Agent"], at=tomorrow)
    conn = sqlite3.connect(site_database(edge, site))
    try:
        assert conn.execute("SELECT COUNT(DISTINCT day) FROM visit_seen").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM visit_days").fetchone()[0] == 2
    finally:
        conn.close()
