from fastapi.testclient import TestClient

from studioapps.pages.config import Settings
from studioapps.pages.db import migrate


def test_health_is_minimal(client: TestClient) -> None:
    body = client.get("/api/v1/health").json()
    assert set(body) == {"status", "version"}


def test_a_fresh_install_gets_the_sample_site(client: TestClient, site_id: str) -> None:
    site = client.get(f"/api/v1/sites/{site_id}").json()
    assert site["name"] == "Lumen"
    pages = client.get(f"/api/v1/sites/{site_id}/pages").json()
    assert [p["slug"] for p in pages] == ["/", "/features", "/about"]
    assert pages[0]["section_count"] == 6


def test_restart_does_not_add_another_sample(settings: Settings, client: TestClient, site_id: str) -> None:
    from studioapps.pages.app import create_app
    from studioapps.pages.sites import list_sites

    with TestClient(create_app(settings)):
        pass
    assert len(list_sites(settings)) == 1
    assert migrate(settings) == []


def test_page_detail(client: TestClient, site_id: str) -> None:
    page = client.get(f"/api/v1/sites/{site_id}/pages/home").json()
    assert page["sections"][1]["component"] == "core/hero"
    assert page["sections"][1]["variant"] == "image-right"


def test_preview_renders_the_page(client: TestClient, site_id: str) -> None:
    r = client.get(f"/api/v1/sites/{site_id}/preview/home")
    assert r.status_code == 200
    assert "script-src 'self';" in r.headers["content-security-policy"]  # files from the app only, never inline
    html = r.text
    assert '<h1 class="hero__heading">Do the work. Skip the clutter.</h1>' in html
    assert f'src="/site/{site_id}/assets/hero.webp"' in html
    assert f'href="/site/{site_id}/features"' in html  # nav links point inside the preview
    assert "<script" not in html
    assert "--ps-accent: #A34D26;" in html
    body = html.split("<body>", 1)[1]
    assert body.index('ps-section ps-c-core-nav"') < body.index('<main id="main">')
    assert body.index('ps-section ps-c-core-footer"') > body.index("</main>")


def test_nav_marks_the_current_page(client: TestClient, site_id: str) -> None:
    html = client.get(f"/site/{site_id}/features").text
    assert 'class="nav__link is-current" href="/site/' in html
    assert "<title>Features · Lumen</title>" in html


def test_dev_site_and_assets(client: TestClient, site_id: str) -> None:
    assert client.get(f"/site/{site_id}/").status_code == 200
    assert client.get(f"/site/{site_id}/about").status_code == 200
    assert client.get(f"/site/{site_id}/nope").status_code == 404
    image = client.get(f"/site/{site_id}/assets/hero.webp")
    assert image.status_code == 200 and image.headers["content-type"] == "image/webp"
    assert client.get(f"/site/{site_id}/assets/../site.db").status_code == 404
    assert client.get(f"/site/{site_id}/assets/%2e%2e/site.db").status_code == 404


def test_unknown_site_and_page(client: TestClient, site_id: str) -> None:
    assert client.get("/api/v1/sites/site_doesnotexist").status_code == 404
    assert client.get("/api/v1/sites/../../etc").status_code == 404
    r = client.get(f"/api/v1/sites/{site_id}/pages/nope")
    assert r.status_code == 404 and r.headers["content-type"] == "application/problem+json"
    assert client.get("/site/not-a-site-id/").status_code == 404


def test_components_palette(client: TestClient) -> None:
    items = client.get("/api/v1/components").json()
    assert any(c["id"] == "core/hero" and "variants" in c for c in items)
    detail = client.get("/api/v1/components/core/hero").json()
    assert "{{heading}}" in detail["html"]


def test_web_app_routes_fall_back_to_index(client: TestClient) -> None:
    r = client.get("/pages/anything")
    assert r.status_code == 200 and "<html" in r.text.lower()
    assert client.get("/api/v1/nope").status_code == 404
