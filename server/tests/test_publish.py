import io
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from publishstudio.config import Settings
from publishstudio.render.page import relative_resolver


def _publish(client: TestClient, site_id: str) -> dict:  # type: ignore[type-arg]
    r = client.post(f"/api/v1/sites/{site_id}/publish")
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _public(settings: Settings, site_id: str) -> Path:
    return settings.sites_dir / site_id / "public"


def test_relative_addresses() -> None:
    at_post = relative_resolver("/blog/my-post")
    assert at_post("/features") == "../../features/"
    assert at_post("/") == "../../"
    assert at_post("assets/hero.webp") == "../../assets/hero.webp"
    assert at_post("/about#team") == "../../about/#team"
    assert at_post("#top") == "#top" and at_post("https://x.example/a") == "https://x.example/a"
    assert at_post("mailto:a@b.c") == "mailto:a@b.c"
    at_home = relative_resolver("/")
    assert at_home("/features") == "./features/" and at_home("/blog/feed.xml") == "./blog/feed.xml"


def test_publish_writes_the_site(client: TestClient, settings: Settings, site_id: str) -> None:
    report = _publish(client, site_id)
    assert report["pages"] == 3 and report["written"] > 3 and report["removed"] == 0
    assert any("site's address" in w for w in report["warnings"])
    out = _public(settings, site_id)
    for rel in ("index.html", "features/index.html", "about/index.html", "404.html", "robots.txt",
                "assets/hero.webp", "assets/fonts/gelasio.woff2"):  # fmt: skip
        assert (out / rel).is_file(), rel
    assert not (out / "sitemap.xml").exists()  # no address set yet
    home = (out / "index.html").read_text()
    assert 'href="./features/"' in home and 'src="./assets/hero.webp"' in home
    assert 'url("./assets/fonts/gelasio.woff2")' in home and "/site/" not in home
    features = (out / "features/index.html").read_text()
    assert 'href="../about/"' in features and 'href="../"' in features
    not_found = (out / "404.html").read_text()
    assert "Page not found" in not_found and 'href="/features/"' in not_found


def test_second_publish_only_writes_changes(client: TestClient, settings: Settings, site_id: str) -> None:
    first = _publish(client, site_id)
    again = _publish(client, site_id)
    assert again["written"] == 0 and again["unchanged"] == first["written"] + first["unchanged"]
    section = client.get(f"/api/v1/sites/{site_id}/pages/about").json()["sections"][1]
    client.patch(f"/api/v1/sites/{site_id}/sections/{section['id']}", json={"values": {"body": "Changed."}})
    changed = _publish(client, site_id)
    assert changed["written"] == 1
    client.patch(f"/api/v1/sites/{site_id}/pages/about", json={"status": "draft"})
    gone = _publish(client, site_id)
    assert gone["removed"] == 1 and not (_public(settings, site_id) / "about/index.html").exists()
    home = (_public(settings, site_id) / "index.html").read_text()
    assert ">About</a>" not in home.split("</header>")[0]  # menu link to the draft is left out
    history = client.get(f"/api/v1/sites/{site_id}/publish/history").json()
    assert len(history) == 4 and history[0]["removed"] == 1 and history[0]["by"] == "Olive Owner"


def test_publishing_settings_and_seo(client: TestClient, settings: Settings, site_id: str) -> None:
    url = f"/api/v1/sites/{site_id}/publishing"
    assert client.put(url, json={"value": {"url": "https://example.com/path"}}).status_code == 409
    assert client.put(url, json={"value": {"url": "ftp://example.com"}}).status_code == 409
    bad = {"url": "https://lumen.example", "analytics": {"provider": "goatcounter", "endpoint": "javascript:x"}}
    assert client.put(url, json={"value": bad}).status_code == 409
    good = {"url": "https://lumen.example/", "shareImage": "assets/hero.webp",
            "analytics": {"provider": "goatcounter", "endpoint": "https://stats.lumen.example"}}  # fmt: skip
    saved = client.put(url, json={"value": good}).json()
    assert (
        saved["url"] == "https://lumen.example"
        and saved["analytics"]["endpoint"] == "https://stats.lumen.example/count"
    )
    client.patch(f"/api/v1/sites/{site_id}/pages/about", json={"seo": {"description": "About us", "noindex": True}})
    report = _publish(client, site_id)
    assert report["warnings"] == []
    out = _public(settings, site_id)
    features = (out / "features/index.html").read_text()
    assert '<link rel="canonical" href="https://lumen.example/features/">' in features
    assert '<meta property="og:image" content="https://lumen.example/assets/hero.webp">' in features
    assert (
        '<script data-goatcounter="https://stats.lumen.example/count" async src="https://stats.lumen.example/count.js">'
        in features
    )
    about = (out / "about/index.html").read_text()
    assert '<meta name="robots" content="noindex">' in about
    sitemap = (out / "sitemap.xml").read_text()
    assert "<loc>https://lumen.example/</loc>" in sitemap and "<loc>https://lumen.example/features/</loc>" in sitemap
    assert "about" not in sitemap  # noindex pages stay out
    assert "Sitemap: https://lumen.example/sitemap.xml" in (out / "robots.txt").read_text()
    # The editor's preview never carries analytics.
    assert "goatcounter" not in client.get(f"/api/v1/sites/{site_id}/preview/features").text


def test_umami_and_plausible(client: TestClient, site_id: str) -> None:
    url = f"/api/v1/sites/{site_id}/publishing"
    umami = {
        "provider": "umami",
        "script": "https://u.example/script.js",
        "website": "1b9e8b9a-2f1e-4b3c-9d6a-0123456789ab",
    }
    assert client.put(url, json={"value": {"analytics": umami}}).status_code == 200
    assert client.put(url, json={"value": {"analytics": umami | {"website": "x"}}}).status_code == 409
    plausible = {"provider": "plausible", "domain": "lumen.example"}
    assert client.put(url, json={"value": {"analytics": plausible}}).json()["analytics"]["script"] == (
        "https://plausible.io/js/script.js"
    )


def test_collections_feeds_and_downloads(client: TestClient, settings: Settings, site_id: str) -> None:
    client.put(f"/api/v1/sites/{site_id}/publishing", json={"value": {"url": "https://lumen.example"}})
    blog = client.post(f"/api/v1/sites/{site_id}/collections", json={"preset": "blog"}).json()
    guides = client.post(f"/api/v1/sites/{site_id}/collections", json={"preset": "guides"}).json()
    post = client.post(
        f"/api/v1/sites/{site_id}/collections/{blog['id']}/items", json={"values": {"title": "First"}}
    ).json()
    client.patch(
        f"/api/v1/sites/{site_id}/items/{post['id']}", json={"status": "published", "published_at": "2026-01-01"}
    )
    draft = client.post(
        f"/api/v1/sites/{site_id}/collections/{blog['id']}/items", json={"values": {"title": "Secret"}}
    ).json()
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buf = io.BytesIO()
    writer.write(buf)
    pdf = client.post(f"/api/v1/sites/{site_id}/media", files={"file": ("g.pdf", buf.getvalue())}).json()
    guide = client.post(f"/api/v1/sites/{site_id}/collections/{guides['id']}/items",
                        json={"values": {"title": "Guide", "file": pdf["path"]}}).json()  # fmt: skip
    client.patch(
        f"/api/v1/sites/{site_id}/items/{guide['id']}", json={"status": "published", "published_at": "2026-01-01"}
    )

    report = _publish(client, site_id)
    assert report["items"] == 2
    out = _public(settings, site_id)
    assert (out / "blog/first/index.html").is_file() and not (out / "blog/secret/index.html").exists()
    assert not (out / "blog/item-template/index.html").exists()
    post_html = (out / "blog/first/index.html").read_text()
    assert 'href="../../blog/"' in post_html and '<meta property="og:type" content="article">' in post_html
    feed = (out / "blog/feed.xml").read_text()
    assert "<link>https://lumen.example/blog/first/</link>" in feed and "Secret" not in feed
    guides_html = (out / "guides/index.html").read_text()
    assert f'href="../dl/{guide["id"]}/"' in guides_html
    stub = (out / f"dl/{guide['id']}/index.html").read_text()
    assert f"url=../../{pdf['path']}" in stub and (out / pdf["path"]).is_file()
    assert "https://lumen.example/blog/first/" in (out / "sitemap.xml").read_text()
    assert draft["id"] not in json.dumps(sorted(p.name for p in out.rglob("*")))


def test_published_files_preview(client: TestClient, site_id: str) -> None:
    assert client.get(f"/published/{site_id}/").status_code == 404  # not published yet
    _publish(client, site_id)
    assert "Do the work." in client.get(f"/published/{site_id}/").text
    assert client.get(f"/published/{site_id}/features/").status_code == 200
    r = client.get(f"/published/{site_id}/nope/")
    assert r.status_code == 404 and "Page not found" in r.text
    sneaky = client.get(f"/published/{site_id}/%2e%2e/site.db")
    assert sneaky.status_code == 404 and b"SQLite" not in sneaky.content
    assert (
        re.search(r"\.publishstudio-manifest", client.get(f"/published/{site_id}/.publishstudio-manifest.json").text)
        is None
    )


def test_only_owners_publish(client: TestClient, settings: Settings, site_id: str) -> None:
    import sqlite3

    from publishstudio import auth

    conn = sqlite3.connect(settings.main_database)
    conn.row_factory = sqlite3.Row
    auth.create_user(conn, "ed@example.com", "Ed", "editor password!", "user")
    conn.commit()
    client.cookies.clear()
    r = client.post("/api/v1/auth/login", json={"email": "ed@example.com", "password": "editor password!"})
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    assert client.post(f"/api/v1/sites/{site_id}/publish").status_code == 403
