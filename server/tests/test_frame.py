"""One navigation bar and footer on every page (0.44)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import frame, templates
from studioapps.pages.config import Settings
from studioapps.pages.render.components import Library, core_library
from studioapps.pages.sites import site_db


@pytest.fixture(scope="module")
def lib() -> Library:
    root = Path(__file__).resolve().parents[2]
    return core_library(root / "core-sections", root / "core-libraries")


def _pages(client: TestClient, site_id: str) -> dict[str, dict[str, Any]]:
    base = f"/api/v1/sites/{site_id}/pages"
    return {p["id"]: client.get(f"{base}/{p['id']}").json() for p in client.get(base).json()}


def _ends(page: dict[str, Any]) -> tuple[Any, ...]:
    return tuple((s["component"], s["variant"], s["values"]) for s in page["sections"] if s["component"] in ENDS)


ENDS = ("core/nav", "core/footer")


def _one(page: dict[str, Any], component: str) -> dict[str, Any]:
    return next(s for s in page["sections"] if s["component"] == component)


def test_a_change_on_any_page_is_on_every_page(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}"
    pages = _pages(client, site_id)
    assert len(pages) > 2 and len({json.dumps(_ends(p)) for p in pages.values()}) == 1
    ids = {pid: [s["id"] for s in p["sections"]] for pid, p in pages.items()}
    about = next(p for p in pages.values() if p["slug"] != "/")

    nav, foot = _one(about, "core/nav"), _one(about, "core/footer")
    client.patch(f"{base}/sections/{nav['id']}", json={"values": {**nav["values"], "sticky": False}})
    client.patch(f"{base}/sections/{foot['id']}", json={"variant": "columns"})
    after = _pages(client, site_id)
    for pid, page in after.items():
        assert _one(page, "core/nav")["values"]["sticky"] is False
        assert _one(page, "core/footer")["variant"] == "columns"
        assert [s["id"] for s in page["sections"]] == ids[pid]  # an editor open elsewhere still fits
    # Other sections stay their page's own.
    other = next(s for s in about["sections"] if s["component"] not in ENDS)
    client.patch(f"{base}/sections/{other['id']}", json={"values": {"heading": "Only here"}})
    assert sum("Only here" in json.dumps(p) for p in _pages(client, site_id).values()) == 1

    # Taking it off one page takes it off all; adding one puts it back, at the top.
    client.delete(f"{base}/sections/{nav['id']}")
    assert not any("core/nav" in json.dumps(p["sections"]) for p in _pages(client, site_id).values())
    client.post(f"{base}/pages/{about['id']}/sections", json={"component": "core/nav", "position": 0})
    assert all(p["sections"][0]["component"] == "core/nav" for p in _pages(client, site_id).values())
    assert all(p["sections"][-1]["component"] == "core/footer" for p in _pages(client, site_id).values())

    # New pages, copies and collections have them too.
    client.post(f"{base}/pages", json={"title": "New"})
    client.post(f"{base}/pages/{about['id']}/duplicate")
    client.post(f"{base}/collections", json={"preset": "blog", "name": "News", "path": "/news"})
    assert len({json.dumps(_ends(p)) for p in _pages(client, site_id).values()}) == 1


def test_an_older_version_keeps_the_sites_frame(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}"
    home = _pages(client, site_id)["home"]
    client.post(f"{base}/publish", json={})
    nav = _one(home, "core/nav")
    client.patch(f"{base}/sections/{nav['id']}", json={"values": {**nav["values"], "sticky": False}})
    versions = client.get(f"{base}/pages/home/versions").json()
    versions = versions if isinstance(versions, list) else versions["versions"]
    r = client.post(f"{base}/pages/home/versions/{versions[-1]['id']}/restore")
    assert r.status_code == 200
    assert all(_one(p, "core/nav")["values"]["sticky"] is False for p in _pages(client, site_id).values())


def test_a_deleted_footer_comes_back_from_history(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}"
    client.post(f"{base}/publish", json={})
    before = _pages(client, site_id)
    client.delete(f"{base}/sections/{_one(before['home'], 'core/footer')['id']}")
    assert not any("core/footer" in json.dumps(p["sections"]) for p in _pages(client, site_id).values())
    versions = client.get(f"{base}/pages/home/versions").json()
    live = next(v for v in versions if v["live"])
    client.post(f"{base}/pages/home/versions/{live['id']}/restore")
    assert {json.dumps(_ends(p)) for p in _pages(client, site_id).values()} == {json.dumps(_ends(before["home"]))}


def test_visual_pages_share_it(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}"
    pages = _pages(client, site_id)
    page = next(p for p in pages.values() if p["slug"] != "/" and not p["is_item_template"])
    from studioapps.pages.visual import live_placeholder

    live = live_placeholder("core/nav", {"sticky": True}, None)
    node = {"type": "ps-live", "attributes": {"data-ps-live": "core/nav", "data-ps-values": '{"sticky": true}'}}
    project = {"pages": [{"frames": [{"component": {"type": "wrapper", "components": [node, {"tagName": "h1"}]}}]}]}
    r = client.put(
        f"{base}/pages/{page['id']}/design", json={"project": project, "html": live + "<h1>Drawn</h1>", "css": ""}
    )
    assert r.status_code == 200, r.text
    after = _pages(client, site_id)
    assert all(_one(p, "core/nav")["values"] == {"sticky": True} for p in after.values())

    # The footer it was saved without is still there, and a change elsewhere reaches the drawing.
    nav = _one(after["home"], "core/nav")
    client.patch(f"{base}/sections/{nav['id']}", json={"values": {"sticky": False}})
    design = client.get(f"{base}/pages/{page['id']}/design").json()
    text = json.dumps(design["project"])
    assert "core/footer" in text and '\\"sticky\\": false' in text and '\\"sticky\\": true' not in text
    html = client.post(f"{base}/preview", json={"page": page["id"]}).text
    assert "<h1>Drawn</h1>" in html and 'class="foot' in html and "nav--sticky" not in html.split("</style>")[1]


def test_sites_from_before_are_settled_once(client: TestClient, site_id: str, settings: Settings, lib: Library) -> None:
    pages = _pages(client, site_id)
    about = next(p for p in pages.values() if p["slug"] != "/")
    with site_db(settings, site_id) as conn:
        ends = frame.placements(templates.site_library(conn, lib))
        conn.execute("UPDATE site SET settings = json_remove(settings, '$.shared_frame')")
        conn.execute("DELETE FROM sections WHERE id = ?", (_one(about, "core/nav")["id"],))
        conn.execute("UPDATE sections SET \"values\" = '{}' WHERE id = ?", (_one(about, "core/footer")["id"],))
        assert frame.settle(conn, ends) is True
        assert frame.settle(conn, ends) is False
    after = _pages(client, site_id)
    assert {json.dumps(_ends(p)) for p in after.values()} == {json.dumps(_ends(pages["home"]))}
    kept = client.get(f"/api/v1/sites/{site_id}/pages/{about['id']}/versions").json()
    assert kept  # how it was is in its history


@pytest.mark.parametrize(
    ("component", "variant", "key"),
    [("core/cards-grid", None, "columns"), ("core/cards-grid", "bento", "columns"), ("core/gallery", None, "columns"),
     ("core/post-list", None, "columns"), ("core/plan-cards", "switch", "columns"), ("core/columns", None, "across"),
     ("core/logos", "grid", "columns"), ("core/team", None, "columns"), ("core/stats", "bento", "columns")],
)  # fmt: skip
def test_card_sections_take_a_number_of_columns(lib: Library, component: str, variant: str | None, key: str) -> None:
    found = lib.get(component)
    assert found is not None
    field = next(f for f in found.fields_for(variant) if f["key"] == key)
    assert {"2", "3"} <= {*field["options"]}
    assert f'data-ps-cols="{{{{{key}}}}}' in found.variation(variant).html
