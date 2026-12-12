"""The Demo module's sample business (demo.py): Swan River Yoga's website and six months of visits.

`tests/demo/pages-demo.json` is Demo's document for Pages, made with
`studio-demo build --app pages --now 2026-12-12T07:30:00Z` (studioappsorg/demo). Make it again
when the format or the sample business changes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from test_hub import _signed, gateway, hub_settings, person

from studioapps.pages.config import Settings

__all__ = ["gateway", "hub_settings"]

DOC: dict[str, Any] = json.loads((Path(__file__).parent / "demo" / "pages-demo.json").read_text())
BASE = "/_studio/accounts/acme"


def body(**changes: Any) -> dict[str, Any]:
    return {**DOC, "business": {"name": "Swan River Yoga"}, "people": {"priya": "usr_priya"}, "refs": {},
            "replace": False, **changes}  # fmt: skip


def test_makes_the_site_and_its_visits(gateway: TestClient, hub_settings: Settings) -> None:
    assert gateway.post(f"{BASE}/provision", json={"account_id": "acc_acme1"}, headers=_signed()).status_code == 200
    assert gateway.get("/_studio/manifest").json()["demo"] == {"format": 1}
    # Pages' own untouched sample doesn't count: the account is still empty.
    assert gateway.get("/pages/api/v1/sites", headers=person()).json()
    assert gateway.get(f"{BASE}/demo", headers=_signed()).json() == {"empty": True, "format": 1}

    r = gateway.post(f"{BASE}/demo/load", json=body(), headers=_signed())
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["counts"]["pages"] == 9 and result["counts"]["posts"] == 8 and result["counts"]["members"] == 1
    assert result["counts"]["published"] >= 8
    assert result["warnings"] == [], result["warnings"]
    assert gateway.get(f"{BASE}/demo", headers=_signed()).json()["empty"] is False

    owner_sites = gateway.get("/pages/api/v1/sites", headers=person()).json()
    sites = owner_sites if isinstance(owner_sites, list) else owner_sites["data"]
    assert [s["name"] for s in sites] == ["Swan River Yoga"]  # the sample went
    site = result["ids"]["site"]
    # Priya, an everyday user, manages it.
    mine = gateway.get("/pages/api/v1/sites", headers=person(user="usr_priya", role="user")).json()
    assert [s["id"] for s in (mine if isinstance(mine, list) else mine["data"])] == [site]

    visits = gateway.get(f"/pages/api/v1/sites/{site}/visits?days=180", headers=person()).json()
    assert visits["detailed"]["on"] is True
    recent = gateway.get(f"/pages/api/v1/sites/{site}/visits/recent", headers=person()).json()["visits"]
    assert recent and all(v["ip"].startswith(("192.0.2.", "198.51.100.", "203.0.113.")) for v in recent if v.get("ip"))

    # It's published: the pages and the posts are files.
    assert hub_settings.hub_root is not None
    public = hub_settings.hub_root / "acme" / "pages" / "sites" / site / "public"
    assert (public / "timetable" / "index.html").is_file()
    assert "Notes from the studio" in (public / "blog" / "index.html").read_text()
    assert (public / "blog" / "what-to-expect-at-your-first-class" / "index.html").is_file()


def test_only_into_an_empty_account_unless_replacing(gateway: TestClient, hub_settings: Settings) -> None:
    gateway.post(f"{BASE}/provision", json={"account_id": "acc_acme1"}, headers=_signed())
    assert gateway.post(f"{BASE}/demo/load", json=body(), headers=_signed()).status_code == 200
    assert gateway.post(f"{BASE}/demo/load", json=body(), headers=_signed()).status_code == 409
    assert gateway.post(f"{BASE}/demo/load", json=body(replace=True), headers=_signed()).status_code == 200
    names = gateway.get("/pages/api/v1/sites", headers=person()).json()
    assert len(names if isinstance(names, list) else names["data"]) == 1
    assert gateway.post(f"{BASE}/demo/load", json=body()).status_code == 401
    bad = json.loads(json.dumps(DOC["records"]))
    bad["site"]["template"]["pages"][0]["sections"][1]["component"] = "core/nonsense"
    r = gateway.post(f"{BASE}/demo/load", json=body(records=bad, replace=True), headers=_signed())
    assert r.status_code == 422, r.text
    assert gateway.get(f"{BASE}/demo", headers=_signed()).json()["empty"] is True  # nothing half made
