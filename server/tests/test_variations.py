import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studioapps.pages.config import Settings
from studioapps.pages.render.components import ComponentError, load_core, parse_component, sample_values

CORE = Path(__file__).resolve().parents[2] / "core-sections"


def _home(client: TestClient, site_id: str) -> dict:  # type: ignore[type-arg]
    return next(p for p in client.get(f"/api/v1/sites/{site_id}/pages").json() if p["slug"] == "/")  # type: ignore[no-any-return]


# --------------------------------------------------------------------------- the format


def test_core_types_are_folders_with_variations() -> None:
    lib = load_core(CORE)
    assert len(lib.all()) == 33
    hero = lib.get("core/hero")
    assert hero is not None
    assert [v.id for v in hero.variations] == ["stacked", "image-right", "image-left", "centered", "wide", "cover"]
    assert hero.default.id == "stacked" and hero.variants == ["image-right", "image-left", "centered", "wide", "cover"]
    cover = hero.variation("cover")
    assert cover.own_html and "hero--cover" in cover.html and [f["key"] for f in cover.fields] == ["shade"]
    assert hero.variation("nope") is hero.default and hero.variation(None) is hero.default
    # A variation's CSS only reaches sections in that variation.
    assert "&.ps-v-cover {\n& .hero--cover" in hero.css
    text = lib.get("core/text")
    assert text is not None and [v.id for v in text.variations] == ["standard"] and text.variants == []
    # Every variation has a name, and its own fields don't clash with the type's.
    for c in lib.all():
        for v in c.variations:
            assert v.name
            assert not {f["key"] for f in v.fields} & {f["key"] for f in c.fields}


def test_older_components_with_variants_still_work() -> None:
    old = parse_component(
        {
            "id": "acme/box", "version": "1.0.0", "fields": [{"key": "t", "type": "text"}],
            "variants": ["wide"], "html": "<div class=box>{{t}}</div>", "css": "&.ps-v-wide .box { width: 100% }",
        },
        "template",
    )  # fmt: skip
    assert [v.id for v in old.variations] == ["standard", "wide"]
    assert old.css == "&.ps-v-wide .box { width: 100% }" and old.variation("wide").html == old.html


@pytest.mark.parametrize(
    ("variations", "problem"),
    [
        ([], "1 to 24"),
        ([{"id": "a"}, {"id": "a"}], "used once"),
        ([{"id": "Bad Name"}], "short lowercase"),
        ([{"id": "a", "shows": ["nope"]}], "shows must list"),
        ([{"id": "a", "fields": [{"key": "t", "type": "text"}]}], "used twice"),
        ([{"id": "a", "html": "{{#if x}}"}], "a:"),
        ([{"id": "a", "css": "</style><script>"}], "close the style"),
    ],
)
def test_bad_variations_are_refused(variations: list, problem: str) -> None:  # type: ignore[type-arg]
    data = {"id": "acme/box", "version": "1.0.0", "fields": [{"key": "t", "type": "text"}], "html": "<p>{{t}}</p>"}
    with pytest.raises(ComponentError, match=problem):
        parse_component(data | {"variations": variations}, "template")


def test_sample_content_shows_a_layout() -> None:
    lib = load_core(CORE)
    hero = lib.get("core/hero")
    assert hero is not None
    sample = sample_values(hero, "assets/x.webp")
    assert sample["heading"] == "Your headline here" and sample["image"] == "assets/x.webp"
    assert [b["style"] for b in sample["buttons"]] == ["primary", "secondary"]
    assert [b["label"] for b in sample["buttons"]] == ["Get started", "Learn more"]


# --------------------------------------------------------------------------- sections


def test_layouts_switch_and_keep_the_content(client: TestClient, site_id: str) -> None:
    home = _home(client, site_id)
    api = f"/api/v1/sites/{site_id}"
    r = client.post(f"{api}/pages/{home['id']}/sections", json={"component": "core/hero", "variant": "cover",
                                                                 "values": {"heading": "Behind"}})  # fmt: skip
    assert r.status_code == 201, r.text
    section = r.json()
    assert section["variant"] == "cover" and section["values"]["shade"] == "soft"  # its own field, at its default

    html = client.get(f"{api}/preview/{home['id']}").text
    sid = section["id"]
    assert f'class="ps-section ps-c-core-hero ps-v-cover" id="s-{sid}"' in html
    assert 'class="hero hero--cover hero--shade-soft"' in html and "Behind" in html

    # Switching keeps the content (and the cover's own field, for switching back).
    moved = client.patch(f"{api}/sections/{sid}", json={"variant": "centered"}).json()
    assert (
        moved["variant"] == "centered" and moved["values"]["heading"] == "Behind" and moved["values"]["shade"] == "soft"
    )
    # The default is stored as no variant, whether chosen by name or cleared.
    assert client.patch(f"{api}/sections/{sid}", json={"variant": "stacked"}).json()["variant"] is None
    r = client.patch(f"{api}/sections/{sid}", json={"variant": "sideways"})
    assert r.status_code == 422 and "no layout called sideways" in r.text
    html = client.get(f"{api}/preview/{home['id']}").text
    assert f'class="ps-section ps-c-core-hero" id="s-{sid}"' in html  # the default, as before 0.12


def test_the_layout_picker_draws_each_layout(client: TestClient, site_id: str) -> None:
    home = _home(client, site_id)
    got = client.post(f"/api/v1/sites/{site_id}/layouts", json={"component": "core/cta", "page": home["id"]}).json()
    assert [v["id"] for v in got["variations"]] == ["standard", "split", "accent"]
    assert [v["default"] for v in got["variations"]] == [True, False, False]
    split = got["variations"][1]
    assert split["ownLayout"] is True and "cta__band--split" in split["html"] and "ps-v-split" in split["html"]
    assert "Get started" in split["html"] and "--ps-accent" in split["html"]  # sample content, in the brand
    # With the section's own content.
    mine = client.post(
        f"/api/v1/sites/{site_id}/layouts",
        json={"component": "core/hero", "page": home["id"], "values": {"heading": "My words"}},
    ).json()
    assert all("My words" in v["html"] for v in mine["variations"])
    assert "hero--shade-soft" in mine["variations"][-1]["html"]
    r = client.post(f"/api/v1/sites/{site_id}/layouts", json={"component": "core/nope", "page": home["id"]})
    assert r.status_code == 422


# --------------------------------------------------------------------------- templates


def test_templates_carry_variations_and_they_are_cleaned(client: TestClient, settings: Settings) -> None:
    folder = Path(__file__).parent / "fixtures" / "starters" / "quiet"
    data = json.loads((folder / "template.json").read_text())
    data["id"] = "com.example.templates.layered"
    data["components"] = [*(data.get("components") or []),
        {
            "id": "acme/note", "version": "1.0.0", "name": "Note", "category": "Content",
            "fields": [{"key": "text", "type": "text"}],
            "html": "<p class=note>{{text}}</p>", "css": "& .note { padding: 1rem }",
            "variations": [
                {"id": "plain", "name": "Plain"},
                {"id": "boxed", "name": "Boxed", "html": "<div class=box onclick=alert(1)><script>x()</script>{{text}}</div>",
                 "css": "& .box { border: 1px solid var(--ps-border) }"},
                {"id": "sneaky", "css": "& .x { background: url(https://evil.example/x.png) }"},
            ],
        }
    ]  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("template.json", json.dumps(data))
        for f in folder.rglob("*"):
            if f.is_file() and f.name != "template.json":
                zf.write(f, f.relative_to(folder).as_posix())
    up = client.post("/api/v1/templates/upload", files={"file": ("t.zip", buf.getvalue(), "application/zip")})
    assert up.status_code == 201, up.text
    removed = " ".join(up.json()["report"]["removed"])
    assert "acme/note.boxed" in removed and "acme/note.sneaky: its CSS was left out" in removed
    site = client.post("/api/v1/sites", json={"template": data["id"]}).json()["id"]
    components = {c["id"]: c for c in client.get(f"/api/v1/sites/{site}/components").json()}
    note = components["acme/note"]
    assert [v["id"] for v in note["variations"]] == ["plain", "boxed", "sneaky"]
    home = _home(client, site)
    r = client.post(f"/api/v1/sites/{site}/pages/{home['id']}/sections",
                    json={"component": "acme/note", "variant": "boxed", "values": {"text": "Hi"}})  # fmt: skip
    assert r.status_code == 201
    html = client.get(f"/api/v1/sites/{site}/preview/{home['id']}").text
    assert '<div class="box">Hi</div>' in html and "onclick" not in html and "x()" not in html
    assert "&.ps-v-boxed {\n& .box { border: 1px solid var(--ps-border) }\n}" in html and "evil.example" not in html

    # Exported, the component keeps its variations (in the 0.12 form).
    body = {"name": "Layered", "id": "com.example.templates.layered2", "version": "1.0.0", "license": "MIT"}
    with zipfile.ZipFile(io.BytesIO(client.post(f"/api/v1/sites/{site}/export", json=body).content)) as zf:
        exported = json.loads(zf.read("template.json"))
    note_json = next(c for c in exported["components"] if c["id"] == "acme/note")
    assert [v["id"] for v in note_json["variations"]] == ["plain", "boxed", "sneaky"]
    assert note_json["css"] == "& .note { padding: 1rem }" and "html" in note_json["variations"][1]


def test_the_visual_editor_gets_a_block_for_each_layout(client: TestClient, site_id: str) -> None:
    blocks = {b["id"]: b for b in client.get(f"/api/v1/sites/{site_id}/blocks").json()}
    assert blocks["core/hero"]["label"] == "Hero: Stacked"
    cover = blocks["core/hero#cover"]
    assert cover["label"] == "Hero: Image behind the text" and "ps-v-cover" in cover["content"]
    assert "hero--shade-soft" in cover["content"]  # its own field at its default
    assert blocks["core/text"]["label"] == "Text"  # one layout: just the name
    assert "core/nav#standard" not in blocks and blocks["core/nav"]["live"]  # live sections: one block
