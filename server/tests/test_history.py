"""History and drafts (0.18): versions, changes since publishing, holding back, restoring."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import versions
from studioapps.pages.config import Settings
from studioapps.pages.publish import public_dir


@pytest.fixture(autouse=True)
def _every_edit_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(versions, "EVERY", timedelta(0))


def _api(site_id: str) -> str:
    return f"/api/v1/sites/{site_id}"


def _about(client: TestClient, site_id: str) -> dict[str, Any]:
    pages = client.get(f"{_api(site_id)}/pages").json()
    page = next(p for p in pages if p["slug"] == "/about")
    return client.get(f"{_api(site_id)}/pages/{page['id']}").json()  # type: ignore[no-any-return]


def _heading_section(page: dict[str, Any]) -> dict[str, Any]:
    return next(s for s in page["sections"] if s["component"] == "core/page-header")  # type: ignore[no-any-return]


def test_publishing_makes_versions_live(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    before = {c["id"] for c in client.get(f"{api}/changes").json()}
    assert before  # never published: every published page is new
    client.post(f"{api}/publish")
    assert client.get(f"{api}/changes").json() == []
    about = _about(client, site_id)
    assert about["live"] is True and about["hold"] is False
    listed = client.get(f"{api}/pages/{about['id']}/versions").json()
    assert listed[0]["reason"] == "published" and listed[0]["live"] and listed[0]["current"]

    # A change shows as a change, on the page list too.
    section = _heading_section(about)
    client.patch(f"{api}/sections/{section['id']}", json={"values": {**section["values"], "heading": "About us, now"}})
    [change] = client.get(f"{api}/changes").json()
    assert change == {"kind": "page", "id": about["id"], "title": about["title"], "where": "/about", "new": False,
                      "hold": False, "removed": False}  # fmt: skip
    summary = next(p for p in client.get(f"{api}/pages").json() if p["id"] == about["id"])
    assert summary["changed"] is True
    client.post(f"{api}/publish")
    assert "About us, now" in (public_dir(settings, site_id) / "about/index.html").read_text()


def test_held_back_changes_stay_off_the_site(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    client.post(f"{api}/publish")
    about = _about(client, site_id)
    section = _heading_section(about)
    old = section["values"]["heading"]
    client.patch(
        f"{api}/sections/{section['id']}", json={"values": {**section["values"], "heading": "Work in progress"}}
    )
    assert client.put(f"{api}/pages/{about['id']}/hold", json={"hold": True}).json() == {"hold": True}
    report = client.post(f"{api}/publish").json()
    page_file = public_dir(settings, site_id) / "about/index.html"
    assert report["heldBack"] == 1 and old in page_file.read_text() and "Work in progress" not in page_file.read_text()
    assert client.get(f"{api}/changes").json()[0]["hold"] is True

    # Chosen in the Publish dialog, it goes out (and the hold is let go).
    client.post(f"{api}/publish", json={"pages": [about["id"]]})
    assert "Work in progress" in page_file.read_text()
    assert client.get(f"{api}/changes").json() == [] and _about(client, site_id)["hold"] is False

    # Publishing only some changes: the rest keep their live versions.
    client.patch(f"{api}/sections/{section['id']}", json={"values": {**section["values"], "heading": "Not yet"}})
    client.post(f"{api}/publish", json={"pages": [], "items": []})
    assert "Work in progress" in page_file.read_text() and "Not yet" not in page_file.read_text()


def test_going_back_to_a_version(client: TestClient, site_id: str) -> None:
    api = _api(site_id)
    client.post(f"{api}/publish")
    about = _about(client, site_id)
    section = _heading_section(about)
    old = section["values"]["heading"]
    client.patch(f"{api}/sections/{section['id']}", json={"values": {**section["values"], "heading": "Oops"}})
    client.delete(f"{api}/sections/{about['sections'][-2]['id']}")  # (the footer is every page's)
    listed = client.get(f"{api}/pages/{about['id']}/versions").json()
    live = next(v for v in listed if v["live"])
    preview = client.get(f"{api}/pages/{about['id']}/versions/{live['id']}/preview").text
    assert old in preview and "Oops" not in preview
    assert client.post(f"{api}/pages/{about['id']}/versions/{live['id']}/restore").status_code == 200
    back = _about(client, site_id)
    assert _heading_section(back)["values"]["heading"] == old and len(back["sections"]) == len(about["sections"])
    assert [s["id"] for s in back["sections"]] == [s["id"] for s in about["sections"]]
    reasons = [v["reason"] for v in client.get(f"{api}/pages/{about['id']}/versions").json()]
    assert reasons[:2] == ["restored", "before-restore"]  # the restore itself can be undone
    assert client.get(f"{api}/changes").json() == []  # back to what's live
    assert client.post(f"{api}/pages/{about['id']}/versions/ver_nope/restore").status_code == 404


def test_posts_have_history_and_drafts(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    blog = client.post(f"{api}/collections", json={"preset": "blog", "name": "Notes", "path": "/notes"}).json()
    item = client.post(f"{api}/collections/{blog['id']}/items", json={"values": {
        "title": "Dials", "body": "First draft. ![A dial](media/dial.webp)"}}).json()  # fmt: skip
    client.patch(f"{api}/items/{item['id']}", json={"status": "published", "published_at": "2026-01-01"})
    client.post(f"{api}/publish")
    post_file = public_dir(settings, site_id) / "notes/dials/index.html"
    assert "First draft." in post_file.read_text()
    assert '<img src="../../media/dial.webp" alt="A dial"' in post_file.read_text()  # pictures in the text point home

    client.patch(f"{api}/items/{item['id']}", json={"values": {"title": "Dials", "body": "Second thoughts."}})
    client.put(f"{api}/items/{item['id']}/hold", json={"hold": True})
    client.post(f"{api}/publish")
    assert "First draft." in post_file.read_text() and "Second thoughts" not in post_file.read_text()
    got = client.get(f"{api}/items/{item['id']}").json()
    assert got["hold"] is True and got["live"] is True
    listed = client.get(f"{api}/items/{item['id']}/versions").json()
    live = next(v for v in listed if v["live"])
    assert "First draft." in client.get(f"{api}/items/{item['id']}/versions/{live['id']}/preview").text
    client.post(f"{api}/items/{item['id']}/versions/{live['id']}/restore")
    assert client.get(f"{api}/items/{item['id']}").json()["values"]["body"].startswith("First draft.")


def test_the_writing_editors_markdown() -> None:
    """The writing editor keeps empty lines as <br />: they become gaps and line breaks, never text."""
    from studioapps.pages.render.fields import render_markdown

    out = render_markdown("One\n\n<br />\n\n> Quote\n>\n> <br />\n\nLine<br />two\n\n* A\n* B")
    assert "&lt;br" not in out and "<p>One</p>" in out and "<p>Line<br>\ntwo</p>" in out
    assert "<li>A</li>" in out
