"""0.26: detailed visits, for visitors who accept the site's cookie question."""

from __future__ import annotations

import dataclasses
import gzip
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import geo, tracking
from studioapps.pages.app import create_app
from studioapps.pages.config import Settings
from studioapps.pages.db import connect, site_database

SAFARI = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
HOST = "lumen.example"


@pytest.fixture
def edge(settings: Settings) -> Settings:
    return dataclasses.replace(settings, edge=True, server_ips=("203.0.113.10",), geo_download=False)


@pytest.fixture
def owner(edge: Settings) -> Iterator[TestClient]:
    from conftest import OWNER

    with TestClient(create_app(edge)) as c:
        r = c.post("/api/v1/auth/setup", json=OWNER)
        c.headers["X-CSRF-Token"] = r.json()["csrf"]
        yield c


@pytest.fixture
def place(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(_folder: Path, address: str) -> dict[str, str]:
        return {"country_code": "AU", "country": "Australia", "region": "Western Australia", "city": "Perth"}

    monkeypatch.setattr(geo, "locate", fake)


def _site(c: TestClient, detailed: bool = True) -> str:
    site = str(c.get("/api/v1/sites").json()[0]["id"])
    c.put(f"/api/v1/sites/{site}/domain", json={"domain": HOST})
    r = c.put(
        f"/api/v1/sites/{site}/publishing",
        json={
            "value": {
                "url": "",
                "analytics": {"provider": "none"},
                "visitors": {"detailed": detailed, "privacy": "/privacy/"},
            }
        },
    )
    assert r.status_code == 200, r.text
    assert c.post(f"/api/v1/sites/{site}/publish").status_code == 200
    return site


def _visitor(c: TestClient, consent: str | None = "yes") -> TestClient:
    v = TestClient(c.app, base_url="https://testserver")
    v.headers.update({"Host": HOST, "User-Agent": SAFARI})
    if consent:
        v.cookies.set("ps_consent", consent)
    return v


def test_published_pages_ask_and_ship_the_script(owner: TestClient) -> None:
    _site(owner)
    v = _visitor(owner, None)
    home = v.get("/")
    assert '<script defer src="/_ps/visits.js" data-privacy="/privacy/"></script>' in home.text
    script = v.get("/_ps/visits.js")
    assert script.status_code == 200 and "ps_consent" in script.text and "globalPrivacyControl" in script.text


def test_without_the_setting_nothing_is_asked_or_kept(owner: TestClient, edge: Settings) -> None:
    _site(owner, detailed=False)
    v = _visitor(owner)
    assert "visits.js" not in v.get("/").text
    assert v.post("/_ps/hit", json={"path": "/"}).status_code == 204
    assert "ps_vid" not in v.cookies


def test_nothing_without_a_yes(owner: TestClient, edge: Settings, place: None) -> None:
    site = _site(owner)
    for consent in (None, "no"):
        v = _visitor(owner, consent)
        r = v.post("/_ps/hit", json={"path": "/"})
        assert r.status_code == 204 and "ps_vid" not in v.cookies
    gpc = _visitor(owner)
    assert gpc.post("/_ps/hit", json={"path": "/"}, headers={"Sec-GPC": "1"}).status_code == 204
    robot = _visitor(owner)
    assert robot.post("/_ps/hit", json={"path": "/"}, headers={"User-Agent": "Googlebot/2.1"}).status_code == 204
    elsewhere = _visitor(owner)
    assert elsewhere.post("/_ps/hit", json={"path": "/"}, headers={"Origin": "https://evil.example"}).status_code == 403
    with connect(site_database(edge, site)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM visitor_visits").fetchone()[0] == 0


def test_a_visit_with_its_pages_time_and_place(owner: TestClient, edge: Settings, place: None) -> None:
    site = _site(owner)
    v = _visitor(owner)
    first = v.post(
        "/_ps/hit", json={"path": "/", "title": "Lumen", "referrer": "https://www.google.com/search?q=lumen"}
    )
    assert first.status_code == 200
    cookie = first.headers["set-cookie"]
    assert "ps_vid=" in cookie and "HttpOnly" in cookie and "Secure" in cookie and "samesite=lax" in cookie.lower()
    assert v.post("/_ps/leave", content=f'{{"view": {first.json()["view"]}, "seconds": 42}}').status_code == 204
    second = v.post("/_ps/hit", json={"path": "/about", "title": "About", "referrer": f"https://{HOST}/"})
    v.post("/_ps/leave", json={"view": second.json()["view"], "seconds": 30})
    # Someone else's page view can't be changed.
    stranger = _visitor(owner)
    other = stranger.post("/_ps/hit", json={"path": "/"}).json()["view"]
    v.post("/_ps/leave", json={"view": other, "seconds": 999})

    recent = owner.get(f"/api/v1/sites/{site}/visits/recent").json()["visits"]
    assert len(recent) == 2
    mine = recent[1]
    assert mine["city"] == "Perth" and mine["country"] == "Australia" and mine["ip"] == "testclient"
    assert (mine["browser"], mine["os"], mine["device"]) == ("Safari", "iOS", "mobile")
    assert mine["referrer"] == "www.google.com" and mine["landing"] == "/" and mine["pages"] == 2
    assert [(p["path"], p["title"], p["seconds"]) for p in mine["journey"]] == [
        ("/", "Lumen", 42),
        ("/about/", "About", 30),
    ]
    assert mine["seconds"] >= 30
    assert recent[0]["journey"][0]["seconds"] == 0

    summary = owner.get(f"/api/v1/sites/{site}/visits").json()["detailed"]
    assert summary["on"] is True and summary["visits"] == 2 and summary["visitors"] == 2
    assert summary["countries"] == [{"name": "Australia", "visits": 2}]
    assert summary["cities"][0]["name"] == "Perth, Western Australia, Australia"
    assert summary["referrers"] == [{"name": "www.google.com", "visits": 1}]


def test_a_new_visit_after_half_an_hour(edge: Settings, owner: TestClient) -> None:
    site = _site(owner)
    now = datetime(2026, 12, 6, 9, 0, tzinfo=UTC)
    with connect(site_database(edge, site)) as conn:
        seen = dict(path="/", title="", referrer="", host=HOST, address="203.0.113.5", user_agent=SAFARI,
                    locate=lambda _ip: dict(geo.BLANK))  # fmt: skip
        vid, _ = tracking.hit(conn, "", moment=now, **seen)  # type: ignore[misc]
        tracking.hit(conn, vid, moment=now + timedelta(minutes=20), **seen)  # type: ignore[arg-type]
        tracking.hit(conn, vid, moment=now + timedelta(minutes=60), **seen)  # type: ignore[arg-type]
        rows = conn.execute("SELECT pages FROM visitor_visits ORDER BY id").fetchall()
        assert [r["pages"] for r in rows] == [2, 1]
        assert conn.execute("SELECT visits FROM visitors WHERE id = ?", (vid,)).fetchone()["visits"] == 2


def test_addresses_go_after_30_days_and_visits_after_400(edge: Settings, owner: TestClient) -> None:
    site = _site(owner)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    with connect(site_database(edge, site)) as conn:
        seen = dict(path="/", title="", referrer="", host=HOST, address="203.0.113.5", user_agent=SAFARI,
                    locate=lambda _ip: dict(geo.BLANK))  # fmt: skip
        tracking.hit(conn, "", moment=start, **seen)  # type: ignore[arg-type]
        tracking.upkeep(conn, start + timedelta(days=29))
        assert conn.execute("SELECT ip FROM visitor_visits").fetchone()["ip"] == "203.0.113.5"
        tracking.upkeep(conn, start + timedelta(days=31))
        assert conn.execute("SELECT ip FROM visitor_visits").fetchone()["ip"] is None
        tracking.upkeep(conn, start + timedelta(days=401))
        assert conn.execute("SELECT COUNT(*) FROM visitor_visits").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM visitors").fetchone()[0] == 0


def test_declining_later_forgets_them(owner: TestClient, edge: Settings, place: None) -> None:
    site = _site(owner)
    v = _visitor(owner)
    v.post("/_ps/hit", json={"path": "/"})
    assert "ps_vid" in v.cookies
    v.cookies.set("ps_consent", "no")
    r = v.post("/_ps/forget")
    assert r.status_code == 204 and "ps_vid=" in r.headers["set-cookie"] and "Max-Age=0" in r.headers["set-cookie"]
    assert "ps_vid" not in v.cookies
    with connect(site_database(edge, site)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM visitors").fetchone()[0] == 0


def test_the_owner_can_forget_a_visitor(owner: TestClient, edge: Settings, place: None) -> None:
    site = _site(owner)
    _visitor(owner).post("/_ps/hit", json={"path": "/"})
    visit = owner.get(f"/api/v1/sites/{site}/visits/recent").json()["visits"][0]
    assert owner.delete(f"/api/v1/sites/{site}/visitors/{visit['visitor']}").status_code == 204
    assert owner.get(f"/api/v1/sites/{site}/visits/recent").json()["visits"] == []
    assert owner.delete(f"/api/v1/sites/{site}/visitors/{visit['visitor']}").status_code == 404


def test_privacy_page_must_be_a_page_or_https(owner: TestClient) -> None:
    site = str(owner.get("/api/v1/sites").json()[0]["id"])
    bad = owner.put(
        f"/api/v1/sites/{site}/publishing",
        json={
            "value": {
                "analytics": {"provider": "none"},
                "visitors": {"detailed": True, "privacy": "javascript:alert(1)"},
            }
        },
    )
    assert bad.status_code == 409


@pytest.mark.parametrize(
    ("agent", "expected"),
    [
        (SAFARI, ("Safari", "iOS", "mobile")),
        ("Mozilla/5.0 (Windows NT 10.0; Win64) Chrome/131.0 Safari/537.36 Edg/131.0", ("Edge", "Windows", "desktop")),
        ("Mozilla/5.0 (Linux; Android 15; Pixel 9) Chrome/131.0 Mobile Safari/537.36", ("Chrome", "Android", "mobile")),
        ("Mozilla/5.0 (Macintosh; Intel Mac OS X 14.6; rv:133.0) Gecko/20100101 Firefox/133.0", ("Firefox", "macOS", "desktop")),
        ("Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) Safari/604.1", ("Safari", "iPadOS", "tablet")),
    ],
)  # fmt: skip
def test_devices(agent: str, expected: tuple[str, str, str]) -> None:
    d = tracking.device(agent)
    assert (d["browser"], d["os"], d["device"]) == expected


def test_referrer_host() -> None:
    assert tracking.referrer_host("https://news.example/a", HOST) == "news.example"
    assert tracking.referrer_host(f"https://www.{HOST}/x", HOST) == ""
    assert tracking.referrer_host("android-app://com.google", HOST) == ""
    assert tracking.referrer_host("", HOST) == ""


def test_locations_are_blank_without_the_database(tmp_path: Path) -> None:
    assert geo.locate(tmp_path, "8.8.8.8") == geo.BLANK
    assert geo.locate(tmp_path, "192.168.1.4") == geo.BLANK
    assert geo.locate(tmp_path, "not an address") == geo.BLANK


def test_location_from_the_database(tmp_path: Path) -> None:
    writer = pytest.importorskip("mmdb_writer")
    from netaddr import IPSet

    db = writer.MMDBWriter(ip_version=6, database_type="DBIP-City-Lite", ipv4_compatible=True)
    db.insert_network(IPSet(["8.8.8.0/24"]), {
        "country": {"iso_code": "US", "names": {"en": "United States"}},
        "subdivisions": [{"names": {"en": "California"}}],
        "city": {"names": {"en": "Mountain View"}},
    })  # fmt: skip
    db.to_db_file(str(geo.path(tmp_path)))
    assert geo.locate(tmp_path, "8.8.8.8") == {
        "country_code": "US", "country": "United States", "region": "California", "city": "Mountain View"
    }  # fmt: skip


def test_download_keeps_nothing_broken(tmp_path: Path) -> None:
    asked: list[str] = []

    def fetch(url: str, to: Path) -> None:
        asked.append(url)
        to.write_bytes(gzip.compress(b"not a database"))

    assert geo.download(tmp_path, fetch, today=datetime(2026, 1, 3).date()) is False
    assert asked == [geo.URL.format(month="2026-01"), geo.URL.format(month="2025-12")]
    assert list(tmp_path.iterdir()) == []
    assert geo.needed(tmp_path)


def test_ips_are_only_for_managers(owner: TestClient) -> None:
    from studioapps.pages.access import AUTHOR_CANT_SEE, MANAGER_ONLY

    assert "/sites/{site_id}/visits/recent" in AUTHOR_CANT_SEE
    assert ("DELETE", "/sites/{site_id}/visitors/{visitor_id}") in MANAGER_ONLY


def test_sqlite_row_shape(edge: Settings, owner: TestClient) -> None:
    """The site database has the new tables after migrating."""
    site = _site(owner)
    conn = sqlite3.connect(site_database(edge, site))
    try:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    finally:
        conn.close()
    assert {"visitors", "visitor_visits", "visitor_views", "visitor_upkeep"} <= names


def test_the_cookie_is_secure_on_https_only(owner: TestClient, place: None) -> None:
    _site(owner)
    plain = TestClient(owner.app, base_url="http://testserver")
    plain.cookies.set("ps_consent", "yes")
    r = plain.post("/_ps/hit", json={"path": "/"}, headers={"Host": HOST, "User-Agent": SAFARI})
    assert "HttpOnly" in r.headers["set-cookie"] and "Secure" not in r.headers["set-cookie"]
    proxied = plain.post(
        "/_ps/hit", json={"path": "/"}, headers={"Host": HOST, "User-Agent": SAFARI, "X-Forwarded-Proto": "https"}
    )
    assert "Secure" in proxied.headers["set-cookie"]
