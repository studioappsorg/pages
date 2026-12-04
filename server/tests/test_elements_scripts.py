import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from studioapps.pages.config import Settings
from studioapps.pages.render.components import ComponentError, core_library, load_core
from studioapps.pages.render.elements import icons
from studioapps.pages.render.placeholders import TemplateError, render, validate
from studioapps.pages.render.scripts import load_libraries

ROOT = Path(__file__).resolve().parents[2]


def _home(client: TestClient, site_id: str) -> dict:  # type: ignore[type-arg]
    return next(p for p in client.get(f"/api/v1/sites/{site_id}/pages").json() if p["slug"] == "/")  # type: ignore[no-any-return]


def _png(color: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), color).save(buf, "PNG")
    return buf.getvalue()


def _add(client: TestClient, site_id: str, component: str, variant: str | None, values: dict) -> dict:  # type: ignore[type-arg]
    home = _home(client, site_id)
    r = client.post(f"/api/v1/sites/{site_id}/pages/{home['id']}/sections",
                    json={"component": component, "variant": variant, "values": values})  # fmt: skip
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


# --------------------------------------------------------------------------- elements


def test_elements_render_and_unknown_ones_are_refused() -> None:
    out = render(
        "{{> buttons buttons}}|{{> icon 'check'}}|{{> icon sym}}|{{> icon bad}}|{{> logo}}",
        {"buttons": [{"label": "Go", "link": "/go", "style": "primary"}], "sym": "◎", "bad": "<script>x",
         "brand": {}, "site": {"name": "Lumen"}},
    )  # fmt: skip
    buttons, check, sym, bad, logo = out.split("|")
    assert buttons == '<div class="ps-buttons"><a class="ps-btn ps-btn--primary" href="/go">Go</a></div>'
    assert check.startswith('<svg class="ps-icon"') and 'aria-hidden="true"' in check
    assert sym == "◎" and bad == "&lt;scr" and logo == "Lumen"  # short text only, escaped
    assert render("{{> buttons nothing}}", {}) == ""
    for wrong in ("{{> nope}}", "{{> icon 'Bad Name'}}", "{{>}}", "{{> buttons a b}}"):
        with pytest.raises(TemplateError):
            validate(wrong)
    assert len(icons()) > 3000 and {"check", "star", "arrow-right", "moon", "orbit", "brand-facebook"} <= set(icons())


def test_icon_fields_take_built_in_icons_or_symbols(client: TestClient, site_id: str) -> None:
    section = _add(client, site_id, "core/feature-list", None, {"heading": "Why", "items": [
        {"icon": "star", "title": "A", "text": "a"}, {"icon": "◎", "title": "B", "text": "b"}, {"title": "C", "text": "c"}]})  # fmt: skip
    html = client.get(f"/api/v1/sites/{site_id}/preview/{_home(client, site_id)['id']}").text
    part = html.split(f'id="s-{section["id"]}"', 1)[1].split("</section>", 1)[0]
    assert part.count('<svg class="ps-icon"') == 1 and ">◎</span>" in part and ">✓</span>" in part


# --------------------------------------------------------------------------- libraries


def test_the_known_libraries_are_pinned_with_licences() -> None:
    libs = load_libraries(ROOT / "core-libraries")
    assert set(libs) == {"jquery", "alpine", "swiper", "glightbox", "motion"}
    for lib in libs.values():
        assert (
            lib.license == "MIT"
            and (lib.folder / "LICENSE.txt").is_file()
            and re.match(r"^\d+\.\d+\.\d+$", lib.version)
        )
        assert lib.js and all((lib.folder / f).stat().st_size > 1000 for f in lib.js)
    lib = core_library(ROOT / "core-sections", ROOT / "core-libraries")
    assert {v.id: v.requires for v in lib.get("core/gallery").variations}["lightbox"] == ("glightbox",)  # type: ignore[union-attr]


def test_a_section_asking_for_an_unknown_library_stops_start_up(tmp_path: Path) -> None:
    folder = tmp_path / "x"
    (folder / "variations" / "a").mkdir(parents=True)
    (folder / "type.json").write_text(
        json.dumps({"id": "core/x", "version": "1.0.0", "fields": [], "variations": ["a"]})
    )
    (folder / "section.html").write_text("<p>x</p>")
    (folder / "variations" / "a" / "variation.json").write_text(json.dumps({"name": "A", "requires": ["leftpad"]}))
    with pytest.raises(ComponentError, match="unknown libraries: leftpad"):
        load_core(tmp_path, load_libraries(ROOT / "core-libraries"))


def test_scripts_come_as_files_in_order_and_only_where_needed(client: TestClient, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    home = _home(client, site_id)
    plain = client.get(f"{api}/preview/{home['id']}").text
    assert "_ps/" not in plain and "<script" not in plain  # nothing needs a script yet

    image = client.post(f"{api}/media", files={"file": ("a.png", _png("#336699"))}).json()["path"]
    section = _add(client, site_id, "core/gallery", "lightbox", {"heading": "Work", "images": [image, image]})
    _add(
        client,
        site_id,
        "core/tabs",
        None,
        {"items": [{"title": "One", "body": "First"}, {"title": "Two", "body": "Second"}]},
    )
    r = client.get(f"{api}/preview/{home['id']}")
    html = r.text
    assert "script-src 'self';" in r.headers["content-security-policy"]
    assert f'data-ps-section="{section["id"]}" data-ps-script="core/gallery#lightbox"' in html
    head = html.split("</head>", 1)[0]
    assert f'<link rel="stylesheet" href="/site/{site_id}/_ps/lib/glightbox-3.3.1/glightbox.min.css">' in head
    srcs = re.findall(r'<script src="([^"]+)"></script>', html)
    base = f"/site/{site_id}/_ps/"
    assert srcs == [
        base + "lib/glightbox-3.3.1/glightbox.min.js", base + "lib/alpine-3.17.5/cdn.min.js", base + "ps.js",
        base + "sections/core--gallery--lightbox.js", base + "start.js",
    ]  # fmt: skip
    assert not re.search(r"<script>(?!try\{var m=localStorage)", html)  # no inline scripts in the preview
    for src in srcs:
        got = client.get(src)
        assert got.status_code == 200 and got.headers["content-type"].startswith("text/javascript"), src
    script = client.get(base + "sections/core--gallery--lightbox.js").text
    assert script.startswith('PS.section("core/gallery#lightbox", function (el, ps) {') and "GLightbox(" in script
    for missing in (
        "lib/glightbox-9.9.9/glightbox.min.js",
        "lib/glightbox-3.3.1/../../x",
        "sections/core--hero--cover.js",
        "evil.js",
    ):
        assert client.get(base + missing).status_code == 404, missing


def test_publishing_copies_what_pages_use(client: TestClient, settings: Settings, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    section = _add(client, site_id, "core/slider", "several", {"slides": [{"title": "A"}, {"title": "B"}]})
    assert client.post(f"{api}/publish").status_code == 200
    public = settings.sites_dir / site_id / "public"
    page = (public / "index.html").read_text()
    assert '<script src="./_ps/lib/swiper-14.5.0/swiper-bundle.min.js"></script>' in page
    assert '<link rel="stylesheet" href="./_ps/lib/swiper-14.5.0/swiper-bundle.min.css">' in page
    for rel in (
        "_ps/ps.js",
        "_ps/start.js",
        "_ps/sections/core--slider--several.js",
        "_ps/lib/swiper-14.5.0/swiper-bundle.min.js",
    ):
        assert (public / rel).is_file(), rel
    assert not (public / "_ps" / "lib" / "jquery-4.1.0").exists()  # only what's used
    about = (public / "about" / "index.html").read_text()
    assert "_ps/" not in about  # a page without such sections loads nothing
    # Gone from the site: gone from the published files.
    client.delete(f"{api}/sections/{section['id']}")
    client.post(f"{api}/publish")
    assert not (public / "_ps" / "lib" / "swiper-14.5.0").exists() and "_ps/" not in (public / "index.html").read_text()


def test_sections_appear_on_scroll_only_when_chosen(client: TestClient, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    home = _home(client, site_id)
    theme = client.get(f"{api}/theme").json()["theme"]
    assert theme["reveal"] is False
    client.put(f"{api}/theme", json={"value": {**theme, "reveal": True}})
    html = client.get(f"{api}/preview/{home['id']}").text
    assert "_ps/lib/motion-14.14.0/motion.js" in html and "_ps/reveal.js" in html
    assert "prefers-reduced-motion" in client.get(f"/site/{site_id}/_ps/reveal.js").text


def test_templates_cannot_bring_scripts_yet(client: TestClient) -> None:
    folder = Path(__file__).parent / "fixtures" / "starters" / "quiet"
    data = json.loads((folder / "template.json").read_text())
    data["id"] = "com.example.templates.scripted"
    data["components"] = [*(data.get("components") or []), {
        "id": "acme/fancy", "version": "1.0.0", "fields": [{"key": "t", "type": "text"}],
        "html": '<div x-data="{a:1}" @click="steal()" data-ps-script="core/gallery#lightbox">{{t}}</div>',
        "variations": [{"id": "a", "script": "fetch('https://evil.example')", "requires": ["jquery"]}],
    }]  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("template.json", json.dumps(data))
        for f in folder.rglob("*"):
            if f.is_file() and f.name != "template.json":
                zf.write(f, f.relative_to(folder).as_posix())
    up = client.post("/api/v1/templates/upload", files={"file": ("t.zip", buf.getvalue(), "application/zip")})
    assert up.status_code == 201, up.text
    removed = " ".join(up.json()["report"]["removed"])
    assert "acme/fancy.a: its script" in removed and "acme/fancy.a: the libraries" in removed
    assert "<div x-data>" in removed and "<div @click>" in removed
    site = client.post("/api/v1/sites", json={"template": data["id"]}).json()["id"]
    _add(client, site, "acme/fancy", None, {"t": "Hi"})
    html = client.get(f"/api/v1/sites/{site}/preview/{_home(client, site)['id']}").text
    assert "data-ps-script" not in html and "_ps/" not in html and "evil.example" not in html


def test_the_editor_lists_icons_and_libraries(client: TestClient) -> None:
    reply = client.get("/api/v1/icons", headers={"Accept-Encoding": "gzip"})
    assert reply.headers["content-encoding"] == "gzip"  # about 1.5 MB, sent as 0.3 MB
    got = reply.json()
    assert len(got["icons"]) > 2400 and got["icons"]["check"] == '<path d="M20 6 9 17l-5-5" />'
    assert "home" in got["tags"]["house"] and "fb" in got["tags"]["brand-facebook"]
    view_box, shapes = got["brands"]["brand-facebook"]
    assert (
        view_box == "0 0 512 512" and shapes.startswith("<path d=") and got["labels"]["brand-instagram"] == "Instagram"
    )
    libs = {x["id"]: x for x in client.get("/api/v1/libraries").json()}
    assert libs["swiper"]["version"] == "14.5.0" and libs["motion"]["license"] == "MIT"


def test_one_question_open_at_a_time_and_the_gallery_slider(client: TestClient, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    _add(
        client,
        site_id,
        "core/faq",
        "one-open",
        {"items": [{"question": "Q1", "answer": "A1"}, {"question": "Q2", "answer": "A2"}]},
    )
    image = client.post(f"{api}/media", files={"file": ("a.png", _png("#a34d26"))}).json()["path"]
    _add(client, site_id, "core/gallery", "slider", {"images": [image, image, image]})
    html = client.get(f"{api}/preview/{_home(client, site_id)['id']}").text
    assert 'data-ps-script="core/faq#one-open"' in html and 'data-ps-script="core/gallery#slider"' in html
    assert html.count('class="swiper-slide"') == 3 and '<ul class="swiper-wrapper"' not in html
    faq = client.get(f"/site/{site_id}/_ps/sections/core--faq--one-open.js").text
    assert "setAttribute('name', 'faq-' + el.id)" in faq
    srcs = re.findall(r'<script src="[^"]*_ps/([^"]+)"></script>', html)
    assert srcs == ["lib/swiper-14.5.0/swiper-bundle.min.js", "ps.js", "sections/core--faq--one-open.js",
                    "sections/core--gallery--slider.js", "start.js"]  # fmt: skip
