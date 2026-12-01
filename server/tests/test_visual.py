"""0.10: pages designed visually (GrapesJS)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import visual
from studioapps.pages.config import Settings


def _pages(client: TestClient, site_id: str) -> dict[str, Any]:
    return {p["slug"]: p for p in client.get(f"/api/v1/sites/{site_id}/pages").json()}


def test_a_sections_page_seeds_a_design(client: TestClient, site_id: str) -> None:
    home = _pages(client, site_id)["/"]
    design = client.get(f"/api/v1/sites/{site_id}/pages/{home['id']}/design").json()
    assert design["visual"] is False and design["project"] is None
    seed = design["html"]
    assert seed.startswith('<div data-ps-live="core/nav"')  # the menu stays live
    assert "ps-c-core-hero" in seed and 'id="s-' not in seed  # the hero becomes editable HTML
    assert f"/site/{site_id}/assets/hero.webp" in seed  # with addresses the canvas can load
    assert seed.rstrip().endswith("></div>") and 'data-ps-live="core/footer"' in seed


def _save(client: TestClient, site_id: str, page_id: str, markup: str, css: str = "") -> Any:
    return client.put(
        f"/api/v1/sites/{site_id}/pages/{page_id}/design",
        json={
            "project": {"pages": [{"component": markup}], "note": f"/site/{site_id}/media/x.webp"},
            "html": markup,
            "css": css,
        },
    )


def test_saving_cleans_and_the_page_renders(client: TestClient, site_id: str, settings: Settings) -> None:
    about = _pages(client, site_id)["/about"]
    values = json.dumps({"sticky": True}).replace('"', "&quot;")
    markup = (
        f'<div data-ps-live="core/nav" data-ps-values="{values}" id="i1"></div>'
        '<section id="hello" class="ps-c-core-text"><h1 onclick="alert(1)">Hello</h1>'
        '<script>alert(1)</script><iframe src="https://evil.example"></iframe>'
        f'<p style="color:red">Text <a href="javascript:alert(1)">x</a></p><img src="/site/{site_id}/assets/hero.webp" alt="">'
        '<button type="button" data-ps-copy="Copy">Copy</button></section>'
        '<div data-ps-live="core/footer" data-ps-values="{}"></div>'
    )
    css = (
        "#hello { color: var(--ps-accent); padding: var(--ps-space-m); }"
        "body { display: none } * { color: red } html, #x { color: red }"
        "#bad { background: url(https://evil.example/x.png); width: expression(1) } @import url(x.css);"
        f"#good {{ background-image: url(/site/{site_id}/assets/hero.webp) }}"
        "@media (max-width: 600px) { #hello { padding: 0 } body { margin: 0 } }"
    )
    r = _save(client, site_id, about["id"], markup, css)
    assert r.status_code == 200, r.text
    stored = client.get(f"/api/v1/sites/{site_id}/pages/{about['id']}/design").json()
    assert stored["visual"] is True
    assert stored["project"]["note"] == f"/site/{site_id}/media/x.webp"  # back to preview addresses
    assert _pages(client, site_id)["/about"]["visual"] is True

    page = client.get(f"/api/v1/sites/{site_id}/preview/{about['id']}").text
    assert '<main id="main" class="ps-design">' in page
    for gone in ("alert(1)", "<script>alert", "<iframe", "onclick", 'style="color:red"', "evil.example", "expression"):
        assert gone not in page, gone
    assert ".ps-design #hello { color: var(--ps-accent); padding: var(--ps-space-m) }" in page
    assert "@media (max-width: 600px) {\n.ps-design #hello { padding: 0 }\n}" in page
    assert f'url("/site/{site_id}/assets/hero.webp")' in page and "body { display: none }" not in page
    assert f'src="/site/{site_id}/assets/hero.webp"' in page
    assert 'data-ps-copy="Copy"' in page and "navigator.clipboard" in page  # the Copy behaviour comes along
    header, rest = page.split('<main id="main"', 1)
    assert "ps-c-core-nav" in header and "ps-c-core-footer" in rest.split("</main>", 1)[1]
    assert ".ps-c-core-text {" in page  # styles of sections placed as HTML

    # Published: relative addresses, as for any page.
    assert client.post(f"/api/v1/sites/{site_id}/publish").status_code == 200
    out = (settings.sites_dir / site_id / "public" / "about" / "index.html").read_text()
    assert 'src="../assets/hero.webp"' in out and 'url("../assets/hero.webp")' in out

    # Back to sections: the page's own sections were kept.
    assert client.delete(f"/api/v1/sites/{site_id}/pages/{about['id']}/design").status_code == 204
    page = client.get(f"/api/v1/sites/{site_id}/preview/{about['id']}").text
    assert "ps-design" not in page and "About Lumen" in page


def test_item_pages_stay_sections(client: TestClient, site_id: str) -> None:
    client.post(f"/api/v1/sites/{site_id}/collections", json={"preset": "blog"})
    item_page = _pages(client, site_id)["/blog/item-template"]["id"]
    assert client.get(f"/api/v1/sites/{site_id}/pages/{item_page}/design").status_code == 409
    assert _save(client, site_id, item_page, "<p>x</p>").status_code == 409


def test_blocks_and_live_drawing(client: TestClient, site_id: str) -> None:
    blocks = {b["id"]: b for b in client.get(f"/api/v1/sites/{site_id}/blocks").json()}
    assert blocks["core/nav"]["live"] and blocks["core/collection-list"]["live"]
    assert not blocks["core/hero"]["live"] and "ps-c-core-hero" in blocks["core/hero"]["content"]
    assert "studio/form" not in blocks and "core/article" not in blocks  # not connected; item pages only
    drawn = client.post(f"/api/v1/sites/{site_id}/live", json={"component": "core/nav", "values": {}}).json()
    assert "ps-c-core-nav" in drawn["html"] and "Lumen" in drawn["html"]
    assert client.post(f"/api/v1/sites/{site_id}/live", json={"component": "core/nope"}).status_code == 404
    css = client.get(f"/api/v1/sites/{site_id}/design.css")
    assert (
        css.headers["content-type"].startswith("text/css")
        and ".ps-c-core-hero {" in css.text
        and "--ps-accent" in css.text
    )


def test_too_large(client: TestClient, site_id: str) -> None:
    about = _pages(client, site_id)["/about"]
    r = _save(client, site_id, about["id"], "<p>" + "x" * (visual.MAX_DESIGN + 10) + "</p>")
    assert r.status_code in (409, 422)


@pytest.mark.parametrize(
    ("css", "kept"),
    [
        ("#a{color:red}", ".ps-design #a { color: red }"),
        (".a, .b > p:hover { margin: 0 }", ".ps-design .a, .ps-design .b > p:hover { margin: 0 }"),
        ("#a{background:url('media/med_x.webp')}", '.ps-design #a { background: url("media/med_x.webp") }'),
        ('#a{background:url("../x")}', ""),
        ("#a{content:'\\41'}", '.ps-design #a { content: "A" }'),  # escapes come out decoded
        (":root{--x:1}", ""),
        ("@font-face{font-family:x;src:url(https://x)}", ""),
        ("@media print{@media screen{#a{color:red}}}", ""),
    ],
)
def test_clean_css(css: str, kept: str) -> None:
    assert visual.clean_css(css) == kept


def test_templates_carry_visual_pages(client: TestClient, site_id: str) -> None:
    import io
    import zipfile

    about = _pages(client, site_id)["/about"]
    markup = '<div data-ps-live="core/nav" data-ps-values="{}"></div><section id="v"><h1>Visual</h1><img src="media/med_missing.webp" alt=""></section>'
    assert _save(client, site_id, about["id"], markup, "#v { padding: var(--ps-space-l) }").status_code == 200
    r = client.post(
        f"/api/v1/sites/{site_id}/export", json={"name": "V", "id": "com.example.templates.v", "version": "1.0.0"}
    )
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        data = json.loads(zf.read("template.json"))
    page = next(p for p in data["pages"] if p["slug"] == "/about")
    assert 'src="assets/media/med_missing.webp"' in page["design"]["html"]
    assert "core/nav@^1" in " ".join(data["requires"])
    data["pages"] = [
        p
        if p["slug"] != "/about"
        else p | {"design": p["design"] | {"html": p["design"]["html"] + "<script>x</script>"}}
        for p in data["pages"]
    ]
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(r.content)) as src, zipfile.ZipFile(buf, "w") as dst:
        for item in src.infolist():
            dst.writestr(item, json.dumps(data) if item.filename == "template.json" else src.read(item.filename))
    up = client.post("/api/v1/templates/upload", files={"file": ("v.zip", buf.getvalue(), "application/zip")})
    assert up.status_code == 201, up.text
    new = client.post("/api/v1/sites", json={"template": "com.example.templates.v"}).json()
    new_about = _pages(client, new["id"])["/about"]
    assert new_about["visual"] is True
    page_html = client.get(f"/api/v1/sites/{new['id']}/preview/{new_about['id']}").text
    assert "<h1>Visual</h1>" in page_html and "<script>x" not in page_html
