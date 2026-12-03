import io
import json
import sqlite3
import stat
import zipfile

from conftest import sign_in_as
from fastapi.testclient import TestClient
from PIL import Image

from studioapps.pages.config import Settings
from studioapps.pages.render.safety import check_css, clean_component_html

PRODUCT = "org.studioapps.templates.product-site"
QUIET = "org.studioapps.templates.quiet"


def _webp() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), "#334455").save(buf, "WEBP")
    return buf.getvalue()


def _template(**changes: object) -> dict[str, object]:
    base: dict[str, object] = {
        "format": "studiosite/1",
        "id": "com.example.templates.test",
        "name": "Test",
        "version": "1.0.0",
        "theme": {"colors": {"light": {"accent": "#225588"}}},
        "components": [
            {
                "id": "acme/box",
                "version": "1.0.0",
                "name": "Box",
                "category": "Content",
                "fields": [{"key": "title", "type": "text"}, {"key": "link", "type": "link"}],
                "html": '<div class="box"><h2>{{title}}</h2><a href="{{link}}">Go</a></div>',
                "css": "& .box { padding: 1rem; background: url(assets/bg.webp); }",
            }
        ],
        "pages": [
            {
                "id": "home",
                "slug": "/",
                "title": "Home",
                "sections": [
                    {"component": "core/nav", "values": {}},
                    {"component": "acme/box", "values": {"title": "Hello", "link": "/about"}},
                ],
            },
            {"id": "about", "slug": "/about", "title": "About", "sections": [{"component": "core/text"}]},
        ],
        "globals": {"siteName": "Acme", "nav": [{"label": "About", "page": "about"}]},
    }
    return base | changes


def _zip(template: dict[str, object] | None = None, extra: dict[str, bytes] | None = None, top: str = "") -> bytes:
    files = {"template.json": json.dumps(template or _template()).encode(), "screenshot.webp": _webp(),
             "assets/bg.webp": _webp(), "README.md": b"# Test\n\nA **test** template."} | (extra or {})  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(top + name, data)
    return buf.getvalue()


def _upload(client: TestClient, data: bytes) -> tuple[int, dict]:  # type: ignore[type-arg]
    r = client.post("/api/v1/templates/upload", files={"file": ("t.zip", data, "application/zip")})
    return r.status_code, r.json()


# --------------------------------------------------------------------------- checks


def test_component_html_is_rebuilt_safely() -> None:
    html, removed = clean_component_html(
        '<div onclick="steal()" style="color:red" class="x {{#if a}}y{{/if}}">'
        '<script>alert(1)</script><a href="javascript:alert(1)">x</a><a href="javascript:{{u}}">y</a>'
        '<a href="{{link}}"{{#if c}} aria-current="page"{{/if}}>ok</a><iframe src="x"></iframe>'
        "<img src=x onerror=alert(1)>{{title}}</div>"
    )
    assert "onclick" not in html and "style=" not in html and "<script" not in html and "alert" not in html
    assert "<iframe" not in html and "onerror" not in html and "javascript:" not in html
    assert 'class="x {{#if a}}y{{/if}}"' in html and "{{title}}" in html
    assert '<a href="{{link}}" {{#if c}} aria-current="page" {{/if}}>ok</a>' in html
    assert any("onclick" in r for r in removed) and any("<script>" in r for r in removed)


def test_css_checks() -> None:
    assert check_css("& .a { color: red; } & .b:hover { color: var(--ps-accent); }") is None
    assert check_css('& q::before { content: "\\201C"; }') is None
    assert check_css("& .a { background: url('assets/x.webp'); }") is None
    for bad in [
        "} body { display: none } .x {",
        "& .a { color: red; }}",
        "@import url(https://evil.example/x.css);",
        "& .a { background: url(https://evil.example/track.gif); }",
        "& .a { background: u\\72l(https://evil.example/x); }",
        "& .a { width: expression(alert(1)); }",
        "& .a { color: red; /* unclosed",
        "</style><script>alert(1)</script>",
    ]:
        assert check_css(bad) is not None, bad


def test_unsafe_zips_are_refused(client: TestClient) -> None:
    def zip_with(name: str, data: bytes = b"x", mode: int | None = None) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("template.json", json.dumps(_template()))
            zf.writestr("screenshot.webp", _webp())
            info = zipfile.ZipInfo(name)
            if mode is not None:
                info.external_attr = mode << 16
            zf.writestr(info, data)
        return buf.getvalue()

    assert _upload(client, b"not a zip")[0] == 422
    assert _upload(client, zip_with("../../evil.json"))[0] == 422
    assert _upload(client, zip_with("/etc/evil.json"))[0] == 422
    assert _upload(client, zip_with("assets/link.webp", b"/etc/passwd", stat.S_IFLNK | 0o777))[0] == 422
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("template.json", json.dumps(_template()))
        zf.writestr("screenshot.webp", _webp())
        zf.writestr("assets/big.txt", b"\0" * 5_000_000)
    status, body = _upload(client, bomb.getvalue())
    assert status == 422 and "far more than its size" in json.dumps(body["report"])
    status, body = _upload(client, _zip(extra={"assets/run.php": b"<?php", "assets/fake.webp": b"<svg onload=x>"}))
    assert status == 201
    removed = " ".join(body["report"]["removed"])
    assert "run.php" in removed and "fake.webp: not a valid image" in removed


def test_bad_template_json_is_explained(client: TestClient) -> None:
    status, body = _upload(client, _zip(_template(format="other")))
    assert status == 422 and "format" in body["detail"]
    t = _template()
    t["components"] = [{"id": "core/hero", "version": "1.0.0", "html": "<p>x</p>"}]  # type: ignore[index]
    status, body = _upload(client, _zip(t))
    assert status == 422 and "can't replace core components" in body["detail"]
    no_shot = io.BytesIO()
    with zipfile.ZipFile(no_shot, "w") as zf:
        zf.writestr("template.json", json.dumps(_template()))
    status, body = _upload(client, no_shot.getvalue())
    assert status == 422 and "screenshot" in body["detail"]


def test_only_owners_upload(client: TestClient, settings: Settings) -> None:

    sign_in_as(client, settings, None)
    assert _upload(client, _zip())[0] == 403


# --------------------------------------------------------------------------- installed


def test_starters_are_installed_and_described(client: TestClient, site_id: str) -> None:
    listed = {t["id"]: t for t in client.get("/api/v1/templates").json()}
    assert listed[PRODUCT]["active_on"] == [site_id] and listed[QUIET]["source"] == "starter"
    d = client.get(f"/api/v1/templates/{QUIET}").json()
    assert [c["id"] for c in d["components"] if c["own"]] == ["quiet/banner", "quiet/note"]
    assert d["fonts"] == ["DM Sans"] and "<strong>" in d["readme_html"]
    assert client.get(f"/api/v1/templates/{QUIET}/screenshot").headers["content-type"] == "image/webp"
    font = client.get(f"/api/v1/templates/{QUIET}/files/assets/fonts/dm-sans.woff2")
    assert font.status_code == 200 and font.content[:4] == b"wOF2"
    assert client.get(f"/api/v1/templates/{QUIET}/files/assets/../template.json").status_code == 404


def test_upload_installs_and_reports(client: TestClient) -> None:
    status, body = _upload(client, _zip(top="test-template/"))
    assert status == 201 and body["template"]["id"] == "com.example.templates.test"
    status, body = _upload(client, _zip(_template(version="1.1.0")))
    assert "Replaced version 1.0.0 with 1.1.0." in body["report"]["warnings"]
    detail = client.get("/api/v1/templates/com.example.templates.test").json()
    assert detail["version"] == "1.1.0" and detail["pages"][0]["sections"] == 2


def test_new_site_from_a_template_uses_its_components_and_fonts(client: TestClient) -> None:
    site = client.post("/api/v1/sites", json={"template": QUIET, "name": "My Quiet Site"}).json()
    sid = site["id"]
    assert site["name"] == "My Quiet Site"
    html = client.get(f"/site/{sid}/").text
    assert 'class="ps-section ps-c-quiet-banner"' in html and "Calm help for busy small teams" in html
    assert f'url("/site/{sid}/assets/fonts/dm-sans.woff2")' in html
    palette = {c["id"] for c in client.get(f"/api/v1/sites/{sid}/components").json()}
    assert {"quiet/banner", "quiet/note", "core/hero"} <= palette


def test_template_output_is_cleaned_when_rendered(client: TestClient, settings: Settings, site_id: str) -> None:
    """Even a component stored without checks can't put a script or javascript: link on a page."""
    evil = {"id": "evil/x", "version": "1.0.0", "fields": [{"key": "u", "type": "text"}],
            "html": '<p onclick="x()">Hi</p><script>alert(1)</script><a href="{{u}}">link</a>'}  # fmt: skip
    conn = sqlite3.connect(settings.sites_dir / site_id / "site.db")
    conn.execute("INSERT INTO components (id, version, source, definition) VALUES ('evil/x', '1.0.0', 'template', ?)",
                 (json.dumps(evil),))  # fmt: skip
    conn.commit()
    secs = [{"component": "evil/x", "values": {"u": "javascript:alert(1)"}}]
    html = client.post(f"/api/v1/sites/{site_id}/preview", json={"page": "about", "sections": secs}).text
    body = html.split("<body>")[1]
    assert "onclick" not in body and "<script" not in body and "javascript:" not in body and "<p>Hi</p>" in body


def test_activate_keeps_content_and_maps_sections(client: TestClient, site_id: str) -> None:
    plan = client.post(f"/api/v1/sites/{site_id}/activate/plan", json={"template": QUIET}).json()
    assert {c["component"] for c in plan["choices"]} == set()  # Product site uses only core components
    preview = client.get(f"/api/v1/sites/{site_id}/preview/template/{QUIET}").text
    assert "--ps-accent: #2F6F5E;" in preview and "Do the work." in preview
    assert f'url("/api/v1/templates/{QUIET}/files/assets/fonts/dm-sans.woff2")' in preview
    assert client.post(f"/api/v1/sites/{site_id}/activate", json={"template": QUIET}).status_code == 200
    html = client.get(f"/site/{site_id}/").text
    assert "--ps-accent: #2F6F5E;" in html and "Do the work." in html  # content kept, design changed
    assert client.get("/api/v1/templates").json()[1]["active_on"] == [site_id]

    # A Quiet section, then back to Product site: the section is offered a replacement.
    page = f"/api/v1/sites/{site_id}/pages/home/sections"
    client.post(page, json={"component": "quiet/note", "values": {"title": "Kept"}})
    plan = client.post(f"/api/v1/sites/{site_id}/activate/plan", json={"template": PRODUCT}).json()
    choice = plan["choices"][0]
    assert choice["component"] == "quiet/note" and choice["installed"] is True
    assert {"core/text", "core/quote"} <= {o["id"] for o in choice["options"]}
    bad = {"template": PRODUCT, "mapping": {"quiet/note": "quiet/banner"}}
    assert client.post(f"/api/v1/sites/{site_id}/activate", json=bad).status_code == 409
    ok = {"template": PRODUCT, "mapping": {"quiet/note": "core/text"}}
    assert client.post(f"/api/v1/sites/{site_id}/activate", json=ok).status_code == 200
    sections = client.get(f"/api/v1/sites/{site_id}/pages/home").json()["sections"]
    assert "quiet/note" not in {s["component"] for s in sections}


def test_unmapped_sections_keep_working(client: TestClient, site_id: str) -> None:
    client.post(f"/api/v1/sites/{site_id}/activate", json={"template": QUIET})
    client.post(
        f"/api/v1/sites/{site_id}/pages/home/sections",
        json={"component": "quiet/note", "values": {"title": "Still here"}},
    )
    client.post(f"/api/v1/sites/{site_id}/activate", json={"template": PRODUCT})
    assert "Still here" in client.get(f"/site/{site_id}/").text


def test_import_pages(client: TestClient, site_id: str) -> None:
    r = client.post(f"/api/v1/sites/{site_id}/pages/import", json={"template": QUIET, "pages": ["about"]})
    new_id = r.json()["pages"][0]
    page = client.get(f"/api/v1/sites/{site_id}/pages/{new_id}").json()
    assert (
        page["slug"] == "/about-2" and page["status"] == "draft" and page["sections"][1]["component"] == "quiet/banner"
    )


def test_export_round_trip(client: TestClient, settings: Settings, site_id: str) -> None:
    upload = client.post(f"/api/v1/sites/{site_id}/media", files={"file": ("p.webp", _webp())}).json()
    section = client.get(f"/api/v1/sites/{site_id}/pages/about").json()["sections"][1]
    client.patch(
        f"/api/v1/sites/{site_id}/sections/{section['id']}", json={"values": {"body": "Hi", "image": upload["path"]}}
    )
    body = {"name": "My Lumen", "id": "com.example.templates.my-lumen", "version": "1.0.0", "license": "MIT"}
    r = client.post(f"/api/v1/sites/{site_id}/export", json=body)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="com.example.templates.my-lumen-1.0.0.zip"' in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        names = set(zf.namelist())
        data = json.loads(zf.read("template.json"))
    assert {"template.json", "screenshot.webp", "README.md", "assets/fonts/gelasio.woff2"} <= names
    assert f"assets/{upload['path']}" in names
    assert data["derivedFrom"] == {"id": PRODUCT, "version": "0.2.1"}
    about = next(p for p in data["pages"] if p["id"] == "about")
    assert about["sections"][1]["values"]["image"] == f"assets/{upload['path']}"
    # It installs again as a template.
    status, result = _upload(client, r.content)
    assert status == 201, result
    structure = client.post(f"/api/v1/sites/{site_id}/export", json=body | {"with_content": False, "pages": ["home"]})
    with zipfile.ZipFile(io.BytesIO(structure.content)) as zf:
        data = json.loads(zf.read("template.json"))
    assert [p["id"] for p in data["pages"]] == ["home"]
    assert all(s["values"] == {} for s in data["pages"][0]["sections"])
    assert [n.get("page") for n in data["globals"]["nav"] if "page" in n] == []  # links to missing pages dropped


def test_active_templates_cannot_be_deleted(client: TestClient) -> None:
    assert client.delete(f"/api/v1/templates/{PRODUCT}").status_code == 409
    assert client.delete(f"/api/v1/templates/{QUIET}").status_code == 204
    assert client.get(f"/api/v1/templates/{QUIET}").status_code == 404


def test_brand_fonts_are_preloaded_and_never_move_text() -> None:
    """The heading and body fonts (upright WOFF2) are fetched with the page and shown only if they're
    there from the start (`optional`), so text never jumps when a font lands (layout shift). Other
    files, such as italics, still swap in."""
    from studioapps.pages.render.theme import font_preloads, theme_css

    theme = {
        "fonts": {"heading": "Gelasio", "body": "DM Sans"},
        "fontFiles": [
            {"family": "Gelasio", "file": "assets/fonts/gelasio.woff2", "weight": "400 700"},
            {"family": "Gelasio", "file": "assets/fonts/gelasio-italic.woff2", "weight": "400 700", "style": "italic"},
            {"family": "DM Sans", "file": "assets/fonts/dm-sans.woff2", "weight": "100 1000"},
            {"family": "Unused", "file": "assets/fonts/unused.woff2"},
        ],
    }
    links = font_preloads(theme, lambda u: "./" + u)
    assert links == (
        '<link rel="preload" href="./assets/fonts/gelasio.woff2" as="font" type="font/woff2" crossorigin>'
        '<link rel="preload" href="./assets/fonts/dm-sans.woff2" as="font" type="font/woff2" crossorigin>'
    )
    css = theme_css(theme)
    assert css.count("font-display: optional") == 2
    assert 'gelasio-italic.woff2") format("woff2"); font-weight: 400 700; font-style: italic; font-display: swap' in css
    assert font_preloads({}) == ""
