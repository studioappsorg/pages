"""The section builder (0.16): layouts as editable HTML and back, Your sections, the API."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import builder
from studioapps.pages.builder import BuilderError, Contract, Unsupported, from_builder, to_builder
from studioapps.pages.config import Settings
from studioapps.pages.render import placeholders as ph
from studioapps.pages.render.components import core_library, sample_values, variation_defaults
from studioapps.pages.render.fields import prepare

ROOT = Path(__file__).resolve().parents[2]


def _norm(html: str) -> str:
    import re

    html = re.sub(r">\s+", ">", html)
    html = re.sub(r"\s+<", "<", html)
    return re.sub(r"\s+", " ", html).strip()


def test_every_built_in_layout_opens_in_the_builder_and_comes_back_the_same() -> None:
    lib = core_library(ROOT / "core-sections", ROOT / "core-libraries")
    count = 0
    for c in lib.all():
        for i, v in enumerate(c.variations):
            variant = None if i == 0 else v.id
            fields = c.fields_for(variant)
            values = prepare(fields, variation_defaults(c, variant, sample_values(c, "media/a.jpg")))
            shown = to_builder(v.html, values)
            again = from_builder(shown, Contract(fields))
            assert _norm(ph.render(again, values)) == _norm(ph.render(v.html, values)), f"{c.id} {v.id}"
            count += 1
    assert count >= 41


def test_placeholders_become_attributes_with_samples() -> None:
    template = (
        '<section class="x">{{#if heading}}<h2>{{heading}}</h2>{{/if}}'
        '<ul>{{#each items}}<li><a href="{{link}}">{{title}}</a> and {{note}}</li>{{/each}}</ul>'
        '{{#if image}}<img src="{{image}}" alt="">{{else}}<p>No picture</p>{{/if}}'
        '<div class="cols cols--{{columns}}">{{> buttons buttons}}</div></section>'
    )
    shown = to_builder(
        template,
        {
            "heading": "Hi",
            "items": [{"link": "/a", "title": "A", "note": "n"}],
            "image": "",
            "columns": "3",
            "buttons": [],
        },
    )
    assert '<h2 data-psb-text="heading" data-psb-if="heading">Hi</h2>' in shown
    assert '<li data-psb-each="items"><a href="/a" data-psb-a-href="link" data-psb-text="title">A</a>' in shown
    assert '<span data-psb-wrap data-psb-text="note">n</span>' in shown
    assert 'data-psb-if="image"' in shown and '<p data-psb-unless="image">No picture</p>' in shown
    assert 'class="cols cols--3" data-psb-t-class="cols cols--{{columns}}"' in shown
    assert '<ps-element name="buttons" value="buttons">' in shown


def test_what_the_builder_cant_show_is_refused_with_a_reason() -> None:
    with pytest.raises(Unsupported, match="starts inside one element"):
        to_builder("{{#if a}}<h3>{{else}}<h2>{{/if}}T{{#if a}}</h3>{{else}}</h2>{{/if}}", {})
    with pytest.raises(Unsupported, match="isn't one element"):
        to_builder("<dl>{{#each items}}<dt>{{a}}</dt><dd>{{b}}</dd>{{/each}}</dl>", {})


def test_builder_html_is_checked_against_the_fields() -> None:
    contract = Contract(
        [
            {"key": "heading", "type": "text"},
            {"key": "people", "type": "list", "fields": [{"key": "name", "type": "text"}]},
        ]
    )
    html = '<section><h2 data-psb-text="heading">X</h2><p data-psb-each="people" data-psb-text="name">Ana</p>{{nope}}</section>'
    out = from_builder(html, contract)
    assert (
        out
        == "<section><h2>{{heading}}</h2>{{#each people}}<p>{{name}}</p>{{/each}}&#123;&#123;nope&#125;&#125;</section>"
    )
    with pytest.raises(BuilderError) as exc:
        from_builder('<h2 data-psb-text="title">X</h2><p data-psb-text="name">Y</p>', contract)
    assert exc.value.problems == [
        "a <h2> is linked to “title”, which isn't one of this section's fields",
        "a <p> is linked to “name”, which isn't one of this section's fields",
    ]
    with pytest.raises(BuilderError, match="A picture isn't linked to a field"):
        from_builder('<img src="/media/cat.jpg" alt="">', contract)
    # Site values and the page are always there.
    assert from_builder('<p data-psb-text="globals.siteName">S</p>', contract) == "<p>{{globals.siteName}}</p>"


def test_builder_styles_become_classes() -> None:
    css, ids = builder.builder_css(
        "#i3k9{color:var(--ps-text);padding:var(--ps-space-m);}#i3k9:hover{color:var(--ps-muted);}"
        "body{margin:0}.thing{color:red}@media (max-width: 480px){#i3k9{padding:0;}}"
    )
    assert ids == {"i3k9": "b-i3k9"}
    assert css == (
        ".b-i3k9 { color:var(--ps-text); padding:var(--ps-space-m); }\n.b-i3k9:hover { color:var(--ps-muted); }\n"
        "@media (max-width: 480px) {\n  .b-i3k9 { padding:0; }\n}"
    )
    html = builder.apply_classes('<h2 id="i3k9" class="t">A</h2><p id="iabc">B</p><p id="keep-me">C</p>', ids)
    assert html == '<h2 class="t b-i3k9">A</h2><p>B</p><p id="keep-me">C</p>'


# --------------------------------------------------------------------------- the API


def _api(site_id: str) -> str:
    return f"/api/v1/sites/{site_id}"


def _components(client: TestClient, site_id: str) -> dict[str, Any]:
    return {c["id"]: c for c in client.get(f"{_api(site_id)}/components").json()}


def _home(client: TestClient, site_id: str) -> str:
    return next(p["id"] for p in client.get(f"{_api(site_id)}/pages").json() if p["slug"] == "/")  # type: ignore[no-any-return]


def test_duplicate_a_layout_change_it_and_save_it(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    opened = client.post(f"{api}/builder/open", json={"type": "core/cta", "layout": "split"}).json()
    assert opened["layout"] == {
        "id": None,
        "from": "split",
        "name": "Text and buttons side by side (copy)",
        "own": False,
        "fields": [],
    }
    assert opened["rootClass"] == "ps-section ps-c-core-cta ps-v-split"
    assert '<h2 data-psb-text="heading">' in opened["html"] and opened["keptCss"].strip()
    html = opened["html"].replace('<h2 data-psb-text="heading">', '<h2 id="ihd1" data-psb-text="heading">')
    draft = {
        "type": "core/cta", "name": "Split, quiet", "html": html, "keptCss": opened["keptCss"],
        "css": "#ihd1{font-family:var(--ps-font-body);color:var(--ps-muted);}",
    }  # fmt: skip

    preview = client.post(f"{api}/builder/preview", json=draft).json()
    assert preview["problems"] == []
    assert '<html data-theme="dark"' in preview["dark"] and '<html data-theme="light"' in preview["light"]
    assert 'class="b-ihd1"' in preview["light"] and ".b-ihd1 { font-family:var(--ps-font-body)" in preview["light"]

    saved = client.post(f"{api}/builder/save", json=draft)
    assert saved.status_code == 200, saved.text
    assert saved.json() == {"type": "core/cta", "layout": "split-quiet"}
    cta = _components(client, site_id)["core/cta"]
    mine = cta["variations"][-1]
    assert mine["id"] == "split-quiet" and mine["name"] == "Split, quiet"
    assert mine["source"] == "pack:local.your-sections"
    folder = settings.data_dir / "packs" / "local.your-sections" / "core-cta-more"
    assert '"extends": "core/cta"' in (folder / "type.json").read_text()
    assert '<h2 class="b-ihd1">{{heading}}</h2>' in (folder / "variations/split-quiet/section.html").read_text()

    # On a page, like any layout.
    home = _home(client, site_id)
    section = client.post(f"{api}/pages/{home}/sections", json={"component": "core/cta", "variant": "split-quiet",
                                                                 "values": {"heading": "Ready?"}}).json()  # fmt: skip
    page = client.get(f"{api}/preview/{home}").text
    assert f'ps-v-split-quiet" id="s-{section["id"]}"' in page and '<h2 class="b-ihd1">Ready?</h2>' in page

    # Opened again, its styles are editable again; saving changes it in place.
    again = client.post(f"{api}/builder/open", json={"type": "core/cta", "layout": "split-quiet"}).json()
    assert again["layout"]["id"] == "split-quiet" and again["layout"]["own"] is True
    assert 'id="ihd1"' in again["html"] and "b-ihd1" not in again["html"]
    assert again["css"].startswith("#ihd1 { font-family:var(--ps-font-body)") and "b-ihd1" not in again["keptCss"]
    r = client.post(f"{api}/builder/save", json={**draft, "layoutId": "split-quiet", "name": "Quiet split",
                                                 "html": again["html"], "css": again["css"], "keptCss": again["keptCss"]})  # fmt: skip
    assert r.json() == {"type": "core/cta", "layout": "split-quiet"}
    assert _components(client, site_id)["core/cta"]["variations"][-1]["name"] == "Quiet split"

    # Kept across restarts.
    from studioapps.pages.app import create_app

    with TestClient(create_app(settings)) as fresh:
        pack = fresh.app.state.library.packs["local.your-sections"]  # type: ignore[attr-defined]
        assert [v.id for v in pack.additions["core/cta"]] == ["split-quiet"]

    # Removing it: sections fall back to the type's first layout.
    assert (
        client.delete(f"{api}/builder/layout", params={"type": "core/cta", "layout": "split-quiet"}).status_code == 204
    )
    assert "split-quiet" not in [v["id"] for v in _components(client, site_id)["core/cta"]["variations"]]
    assert not folder.exists()
    assert client.delete(f"{api}/builder/layout", params={"type": "core/cta", "layout": "split"}).status_code == 404


def test_the_builder_keeps_to_the_brand_and_the_fields(client: TestClient, site_id: str) -> None:
    api = _api(site_id)
    opened = client.post(f"{api}/builder/open", json={"type": "core/text"}).json()
    assert (
        opened["layout"]["from"] is None
        and opened["html"].startswith('<section class="own" id="iown">')
        and "#iown" in opened["css"]
    )
    loud = {"type": "core/text", "name": "Loud", "html": '<section class="own"><h2 id="ia1">Hi</h2></section>',
            "css": "#ia1{color:#ff0066;}"}  # fmt: skip
    r = client.post(f"{api}/builder/save", json=loud)
    assert r.status_code == 422 and "don't follow the brand" in r.json()["detail"]
    assert "a fixed colour (#ff0066)" in client.post(f"{api}/builder/preview", json=loud).json()["problems"][0]
    wrong = {**loud, "css": "", "html": '<section><h2 data-psb-text="title">Hi</h2></section>'}
    r = client.post(f"{api}/builder/save", json=wrong)
    assert r.status_code == 422 and r.json()["problems"] == [
        "a <h2> is linked to “title”, which isn't one of this section's fields"
    ]
    unsafe = {**loud, "css": "", "html": '<section onclick="x()"><script>evil()</script><p>Hi</p></section>'}
    r = client.post(f"{api}/builder/save", json=unsafe)
    assert r.status_code == 422 and "Left out" in r.json()["detail"]
    # Layouts that came with the app can't be changed in place.
    r = client.post(f"{api}/builder/save", json={**loud, "css": "", "layoutId": "standard"})
    assert r.status_code == 422 and "Only layouts made with the builder" in r.json()["detail"]


def test_a_new_section_type(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    fields = [
        {"key": "heading", "type": "text", "label": "Heading"},
        {"key": "people", "type": "list", "label": "People",
         "fields": [{"key": "name", "type": "text", "label": "Name"}, {"key": "photo", "type": "image", "label": "Photo"}]},
    ]  # fmt: skip
    new_type = {"name": "Team", "fields": fields}
    opened = client.post(f"{api}/builder/open", json={"newType": new_type}).json()
    assert opened["type"]["id"] is None and opened["values"]["heading"] == "Heading"
    html = (
        '<section class="own"><div class="ps-container"><h2 data-psb-text="heading">Heading</h2>'
        '<ul><li data-psb-each="people"><img src="" alt="" data-psb-a-src="photo" data-psb-if="photo">'
        '<span data-psb-text="name">Point 1</span></li></ul></div></section>'
    )
    preview = client.post(f"{api}/builder/preview", json={"newType": new_type, "html": html}).json()
    assert preview["problems"] == [] and "<span>Name</span>" in preview["light"]
    r = client.post(f"{api}/builder/save", json={"newType": new_type, "name": "Grid", "html": html})
    assert r.json() == {"type": "own/team", "layout": "grid"}
    team = _components(client, site_id)["own/team"]
    assert team["name"] == "Team" and team["category"] == "Your sections" and team["source"] == "pack"
    assert [v["id"] for v in team["variations"]] == ["grid"]

    # A second layout for it, and a field added to it.
    r = client.post(
        f"{api}/builder/save",
        json={"type": "own/team", "name": "List", "html": html.replace("<ul>", "<ol>").replace("</ul>", "</ol>")},
    )
    assert r.json() == {"type": "own/team", "layout": "list"}
    more = [*fields, {"key": "intro", "type": "text", "label": "Intro"}]
    assert client.put(f"{api}/builder/fields", json={"type": "own/team", "fields": more}).status_code == 200
    assert [f["key"] for f in _components(client, site_id)["own/team"]["fields"]] == ["heading", "people", "intro"]
    assert client.put(f"{api}/builder/fields", json={"type": "core/hero", "fields": more}).status_code == 422
    # A second type with the same name gets an id of its own.
    r = client.post(f"{api}/builder/save", json={"newType": new_type, "name": "Grid", "html": html})
    assert r.json()["type"] == "own/team-2"

    # Removing a type's last layout removes the type.
    client.delete(f"{api}/builder/layout", params={"type": "own/team-2", "layout": "grid"})
    assert "own/team-2" not in _components(client, site_id)
    assert not (settings.data_dir / "packs" / "local.your-sections" / "team-2").exists()


def test_uploads_cant_take_the_builders_pack_id(client: TestClient) -> None:
    import io
    import json
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "pack.json",
            json.dumps({"format": "studiopack/1", "id": "local.your-sections", "name": "X", "version": "1.0.0"}),
        )
        zf.writestr("hero/type.json", json.dumps({"extends": "core/hero"}))
        zf.writestr("hero/variations/x/variation.json", json.dumps({"name": "X"}))
    r = client.post("/api/v1/packs/upload", files={"file": ("p.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 422 and "belongs to the sections made with the builder" in r.json()["detail"]


def test_elements_are_drawn_for_the_canvas(client: TestClient, site_id: str) -> None:
    api = _api(site_id)
    r = client.post(f"{api}/builder/element", json={"name": "icon", "literal": "check"}).json()
    assert r["html"].startswith("<svg")
    r = client.post(f"{api}/builder/element", json={"name": "buttons", "value": "buttons",
                                                     "values": {"buttons": [{"label": "Go", "link": "#", "style": "primary"}]}}).json()  # fmt: skip
    assert "Go" in r["html"]
    assert client.post(f"{api}/builder/element", json={"name": "script"}).status_code == 422
