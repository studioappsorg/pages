"""0.46: the announcement bar, map and hours, video, price list, social links, and drop-down menus."""

from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages.config import Settings

NEW = ["core/announcement", "core/location", "core/video", "core/price-list", "core/social"]


def _api(site_id: str) -> str:
    return f"/api/v1/sites/{site_id}"


def _pages(client: TestClient, site_id: str) -> list[dict[str, Any]]:
    return client.get(f"{_api(site_id)}/pages").json()


def _add(client: TestClient, site_id: str, page: str, component: str, **body: Any) -> dict[str, Any]:
    r = client.post(f"{_api(site_id)}/pages/{page}/sections", json={"component": component, **body})
    assert r.status_code == 201, r.text
    return r.json()


def _preview(client: TestClient, site_id: str, page: str) -> str:
    return client.get(f"{_api(site_id)}/preview/{page}").text


@pytest.mark.parametrize("component", NEW)
def test_every_layout_draws(client: TestClient, site_id: str, component: str) -> None:
    home = _pages(client, site_id)[0]["id"]
    known = {c["id"]: c for c in client.get(f"{_api(site_id)}/components").json()}
    for v in known[component]["variations"]:
        section = _add(client, site_id, home, component, variant=v["id"])
        html = _preview(client, site_id, home)
        assert f'id="s-{section["id"]}"' in html
        client.delete(f"{_api(site_id)}/sections/{section['id']}")


def test_an_announcement_is_above_the_bar_on_every_page(client: TestClient, site_id: str) -> None:
    pages = _pages(client, site_id)
    _add(client, site_id, pages[0]["id"], "core/announcement", position=3, values={"until": "2026-01-03"})
    for page in pages:
        html = _preview(client, site_id, page["id"])
        assert html.index('class="ann ') < html.index("<header")
        assert 'data-preview="true"' in html


def test_a_dated_announcement_waits_for_its_script_when_published(
    client: TestClient, site_id: str, settings: Settings
) -> None:
    home = _pages(client, site_id)[0]["id"]
    _add(client, site_id, home, "core/announcement", values={"until": "2026-01-03"})
    assert client.post(f"{_api(site_id)}/publish").status_code == 200
    public = settings.sites_dir / site_id / "public"
    html = (public / "index.html").read_text()
    assert 'data-until="2026-01-03"' in html and 'data-preview=""' in html
    assert list(public.glob("_ps/sections/*announcement*"))


def test_maps_and_videos_load_nothing_until_asked(client: TestClient, site_id: str) -> None:
    home = _pages(client, site_id)[0]["id"]
    _add(client, site_id, home, "core/location")
    _add(client, site_id, home, "core/video", values={"link": "https://youtu.be/abcdefghijk"})
    r = client.get(f"{_api(site_id)}/preview/{home}")
    assert "<iframe" not in r.text and 'href="https://youtu.be/abcdefghijk"' in r.text
    policy = r.headers["Content-Security-Policy"]
    assert "frame-src https://www.youtube-nocookie.com https://player.vimeo.com https://www.google.com" in policy


def _save(client: TestClient, site_id: str, nav: list[dict[str, Any]]) -> Any:
    globals_ = client.get(f"{_api(site_id)}/globals").json()["globals"]
    return client.put(f"{_api(site_id)}/globals", json={"value": {**globals_, "nav": nav}})


def test_drop_downs(client: TestClient, site_id: str) -> None:
    pages = _pages(client, site_id)
    home, other = pages[0]["id"], pages[1]["id"]
    nav = [
        {
            "label": "About",
            "items": [{"label": "Us", "page": other}, {"label": "Press", "link": "https://example.com"}],
        },
        {"label": "Plain", "page": home},
    ]
    r = _save(client, site_id, nav)
    assert r.status_code == 200, r.text
    assert r.json()["globals"]["nav"] == nav
    html = _preview(client, site_id, other)
    top = html[: html.index("<main")]
    assert '<details class="ps-menu"' in top and 'class="nav__link is-current">About</summary>' in top
    assert re.search(r'<a class="ps-menu__link" href="[^"]*" aria-current="page">Us</a>', top)
    assert '<details class="ps-menu"' not in html[html.index("</main>") :]
    # An entry with nothing under it still needs somewhere to go.
    assert _save(client, site_id, [{"label": "Lost"}]).status_code in (409, 422)
    # A deleted page leaves its drop-down; an empty drop-down leaves the menu.
    assert client.delete(f"{_api(site_id)}/pages/{other}").status_code == 204
    left = client.get(f"{_api(site_id)}/globals").json()["globals"]["nav"]
    assert left[0]["items"] == [{"label": "Press", "link": "https://example.com"}]


def test_a_drop_down_keeps_its_links_when_its_own_page_goes(client: TestClient, site_id: str) -> None:
    pages = _pages(client, site_id)
    home, other = pages[0]["id"], pages[1]["id"]
    _save(client, site_id, [{"label": "More", "page": other, "items": [{"label": "Home", "page": home}]}])
    client.delete(f"{_api(site_id)}/pages/{other}")
    left = client.get(f"{_api(site_id)}/globals").json()["globals"]["nav"]
    assert left == [{"label": "More", "items": [{"label": "Home", "page": home}]}]
