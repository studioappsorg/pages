import io
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from pypdf import PdfWriter


def _pdf(pages: int = 3) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _blog(client: TestClient, site_id: str) -> dict:  # type: ignore[type-arg]
    r = client.post(f"/api/v1/sites/{site_id}/collections", json={"preset": "blog"})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _post(client: TestClient, site_id: str, col: str, values: dict, publish: str | None = "2026-01-02") -> dict:  # type: ignore[type-arg]
    item = client.post(f"/api/v1/sites/{site_id}/collections/{col}/items", json={"values": values}).json()
    if publish:
        item = client.patch(f"/api/v1/sites/{site_id}/items/{item['id']}",
                            json={"status": "published", "published_at": publish}).json()  # fmt: skip
    return item  # type: ignore[no-any-return]


def test_blog_preset_makes_pages(client: TestClient, site_id: str) -> None:
    blog = _blog(client, site_id)
    assert blog["path"] == "/blog" and blog["feed"] is True and blog["preset"] == "blog"
    pages = {p["slug"]: p for p in client.get(f"/api/v1/sites/{site_id}/pages").json()}
    assert "/blog" in pages and pages["/blog/item-template"]["is_item_template"] is True
    index = client.get(f"/api/v1/sites/{site_id}/pages/{blog['indexPage']}").json()
    assert [s["component"] for s in index["sections"]] == [
        "core/nav", "core/page-header", "core/post-list", "core/footer"
    ]  # fmt: skip
    # A blog page: its Posts section shows the blog's posts, and it makes category and tag pages.
    assert index["blog"] == {"collection": blog["id"], "category": "", "tag": "", "archives": True}
    assert index["sections"][2]["values"] == {"heading": "", "perPage": 9}
    assert client.post(f"/api/v1/sites/{site_id}/collections", json={"preset": "blog"}).status_code == 409
    other = client.post(
        f"/api/v1/sites/{site_id}/collections", json={"preset": "blog", "name": "News", "path": "/news"}
    )
    assert other.status_code == 201
    assert client.post(f"/api/v1/sites/{site_id}/collections", json={"preset": "nope"}).status_code == 409


def test_items_drafts_dates_and_listing(client: TestClient, site_id: str) -> None:
    blog = _blog(client, site_id)
    col = blog["id"]
    first = _post(client, site_id, col, {"title": "Hello, world!", "summary": "The first one", "category": "News",
                                          "tags": "launch, Launch, news", "body": "**Hi** there"})  # fmt: skip
    assert first["slug"] == "hello-world" and first["published_at"] == "2026-01-02T00:00:00Z"
    _post(client, site_id, col, {"title": "Hello, world!"}, publish="2026-02-01T09:30:00+08:00")
    _post(client, site_id, col, {"title": "A draft"}, publish=None)
    future = (datetime.now(UTC) + timedelta(days=3)).date().isoformat()
    _post(client, site_id, col, {"title": "Coming soon"}, publish=future)

    html = client.get(f"/site/{site_id}/blog").text
    assert "Hello, world!" in html and "A draft" not in html and "Coming soon" not in html
    assert html.index('href="/site/' + site_id + '/blog/hello-world-2"') < html.index('/blog/hello-world"')
    assert '<time datetime="2026-01-02">2 January 2026</time>' in html
    posts = client.get(f"/site/{site_id}/_ps/posts/{col}.json").json()["posts"]
    first_post = next(p for p in posts if p["slug"] == "hello-world")
    assert [t["name"] for t in first_post["tags"]] == ["launch", "news"]  # trimmed and de-duplicated

    page = client.get(f"/site/{site_id}/blog/hello-world").text
    assert "<title>Hello, world! · Lumen</title>" in page and "<strong>Hi</strong> there" in page
    assert '<meta name="description" content="The first one">' in page
    assert client.get(f"/site/{site_id}/blog/nope").status_code == 404
    assert client.get(f"/site/{site_id}/blog/item-template").status_code == 404  # not a page of its own


def test_draft_addresses_follow_the_title(client: TestClient, site_id: str) -> None:
    col = _blog(client, site_id)["id"]
    item = client.post(
        f"/api/v1/sites/{site_id}/collections/{col}/items", json={"values": {"title": "New post"}}
    ).json()
    url = f"/api/v1/sites/{site_id}/items/{item['id']}"
    assert client.patch(url, json={"values": {"title": "Why we built it"}}).json()["slug"] == "why-we-built-it"
    client.patch(url, json={"status": "published"})
    assert client.patch(url, json={"values": {"title": "Renamed"}}).json()["slug"] == "why-we-built-it"  # links stay


def test_slugs_and_validation(client: TestClient, site_id: str) -> None:
    col = _blog(client, site_id)["id"]
    item = _post(client, site_id, col, {"title": "One"})
    url = f"/api/v1/sites/{site_id}/items/{item['id']}"
    assert client.patch(url, json={"slug": "Not OK"}).status_code == 409
    assert client.patch(url, json={"published_at": "yesterday"}).status_code == 409
    assert client.patch(url, json={"slug": "first"}).json()["slug"] == "first"
    other = _post(client, site_id, col, {"title": "Two"})
    assert client.patch(f"/api/v1/sites/{site_id}/items/{other['id']}", json={"slug": "first"}).status_code == 409
    assert client.patch(url, json={"clear_date": True}).json()["published_at"] is None
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_feed(client: TestClient, site_id: str) -> None:
    col = _blog(client, site_id)["id"]
    _post(client, site_id, col, {"title": "Fish & chips <yum>", "summary": "Tasty", "body": "Text"})
    r = client.get(f"/site/{site_id}/blog/feed.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/rss+xml")
    assert "<title>Fish &amp; chips &lt;yum&gt;</title>" in r.text and "<pubDate>Fri, 02 Jan 2026" in r.text
    assert f"<link>http://testserver/site/{site_id}/blog/fish-chips-yum</link>" in r.text
    home = client.get(f"/site/{site_id}/").text
    assert 'type="application/rss+xml"' in home


def test_guides_downloads(client: TestClient, settings: object, site_id: str) -> None:
    guides = client.post(f"/api/v1/sites/{site_id}/collections", json={"preset": "guides"}).json()
    pdf = client.post(f"/api/v1/sites/{site_id}/media", files={"file": ("Guide.pdf", _pdf(3))}).json()
    assert pdf["mime"] == "application/pdf" and pdf["pages"] == 3 and pdf["kind"] == "file"
    item = _post(client, site_id, guides["id"], {"title": "Getting started", "category": "Basics", "version": "0.5",
                                                  "file": pdf["path"]})  # fmt: skip
    _post(client, site_id, guides["id"], {"title": "Dials", "category": "Charts"})
    html = client.get(f"/site/{site_id}/guides").text
    assert "Download PDF" in html and "3 pp" in html
    assert html.index("Charts") < html.index("Basics")  # sorted by title: Dials, then Getting started
    r = client.get(f"/site/{site_id}/dl/{item['id']}", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == f"/site/{site_id}/{pdf['path']}"
    client.get(f"/site/{site_id}/dl/{item['id']}", follow_redirects=False)
    assert client.get(f"/api/v1/sites/{site_id}/items/{item['id']}").json()["downloads"] == 2
    served = client.get(r.headers["location"])
    assert (
        served.headers["content-type"] == "application/pdf" and served.headers["content-security-policy"] == "sandbox"
    )
    assert client.get(f"/site/{site_id}/dl/nope", follow_redirects=False).status_code == 404


def test_bad_files_are_refused(client: TestClient, site_id: str) -> None:
    for data in (b"%PDF-1.7 this is not really a pdf", b"PK\x03\x04zip", b"#!/bin/sh"):
        assert client.post(f"/api/v1/sites/{site_id}/media", files={"file": ("x.pdf", data)}).status_code == 422
    video = client.post(
        f"/api/v1/sites/{site_id}/media", files={"file": ("clip.mp4", b"\0\0\0\x18ftypisom" + b"\0" * 64)}
    )
    assert video.status_code == 201 and video.json()["kind"] == "video"


def test_item_page_preview_and_template_sample(client: TestClient, site_id: str) -> None:
    blog = _blog(client, site_id)
    sample = client.get(f"/api/v1/sites/{site_id}/preview/{blog['itemPage']}").text
    assert "An example from Blog" in sample
    body = {"collection": blog["id"], "values": {"title": "Unsaved draft", "body": "## Part one"}}
    html = client.post(f"/api/v1/sites/{site_id}/preview/item", json=body).text
    assert "Unsaved draft" in html and "<h2>Part one</h2>" in html


def test_custom_collection_fields(client: TestClient, site_id: str) -> None:
    col = client.post(
        f"/api/v1/sites/{site_id}/collections", json={"preset": "custom", "name": "Team", "path": "/team"}
    ).json()
    url = f"/api/v1/sites/{site_id}/collections/{col['id']}"
    fields = [{"key": "title", "type": "text"}, {"key": "role", "type": "text"}]
    assert client.patch(url, json={"fields": fields, "sort": "title"}).json()["sort"] == "title"
    assert client.patch(url, json={"fields": [{"key": "role", "type": "text"}]}).status_code == 409  # no title
    assert client.patch(url, json={"fields": [*fields, {"key": "slug", "type": "text"}]}).status_code == 409
    assert client.patch(url, json={"fields": [*fields, {"key": "x", "type": "collection"}]}).status_code == 409
    assert client.patch(url, json={"path": "/blog/../x"}).status_code == 409
    assert client.delete(url).status_code == 204
