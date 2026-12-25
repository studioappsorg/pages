import io
import json
import random
import re
import sqlite3
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from studioapps.pages.config import Settings
from studioapps.pages.render import brand
from studioapps.pages.render.theme import color_sets, normalise_theme, theme_css


def _png(color: str = "#1E2430") -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (400, 120), color).save(buf, "PNG")
    return buf.getvalue()


def _upload(client: TestClient, site_id: str, name: str, color: str = "#1E2430") -> str:
    r = client.post(f"/api/v1/sites/{site_id}/media", files={"file": (name, _png(color))})
    assert r.status_code == 201, r.text
    return str(r.json()["path"])


# --------------------------------------------------------------------------- colours


def test_oklch_round_trip_and_mix() -> None:
    for hex_color in ("#A34D26", "#F4EFE6", "#1E2430", "#FFFFFF", "#000000", "#7B3F8C", "#0F8A7E"):
        assert brand.from_oklch(brand.to_oklch(hex_color)) == hex_color
    assert brand.mix("#000000", "#FFFFFF", 0) == "#000000" and brand.mix("#000000", "#FFFFFF", 1) == "#FFFFFF"
    assert round(brand.contrast("#000000", "#FFFFFF"), 1) == 21.0


def test_the_dark_set_is_made_and_reads_well() -> None:
    """For every preset and for many random brands, the dark set made from the light one passes every
    contrast check, keeps the accent's hue, and is dark."""
    rng = random.Random(7)
    brands = [p["colors"] for p in brand.PRESETS]
    for _ in range(200):
        brands.append(
            {
                "bg": brand.from_oklch((rng.uniform(0.9, 1), rng.uniform(0, 0.04), rng.uniform(0, 360))),
                "text": brand.from_oklch((rng.uniform(0.1, 0.3), rng.uniform(0, 0.05), rng.uniform(0, 360))),
                "accent": f"#{rng.randrange(0x1000000):06X}",
            }
        )
    for chosen in brands:
        dark = brand.dark_from(chosen)
        everything = brand.complete(dark)
        assert brand.contrast_report(everything, dark) == [], (chosen, dark)
        assert brand.to_oklch(dark["bg"])[0] <= 0.205
        _, light_c, light_h = brand.to_oklch(chosen["accent"])
        _, dark_c, dark_h = brand.to_oklch(dark["accent"])
        if light_c > 0.05 and dark_c > 0.05:  # a colourful accent stays the same colour
            assert min(abs(light_h - dark_h), 360 - abs(light_h - dark_h)) < 12, (chosen["accent"], dark["accent"])


def test_contrast_problems_come_with_fixes() -> None:
    chosen = {"bg": "#FFFFFF", "text": "#999999", "accent": "#F5D90A"}
    problems = {p["check"]: p for p in brand.contrast_report(brand.complete(chosen), chosen)}
    assert set(problems) == {"Text on the background", "Buttons against the background"}
    text = problems["Text on the background"]
    assert text["color"] == "text" and text["ratio"] < 4.5
    assert brand.contrast(text["suggestion"], "#FFFFFF") >= 4.5
    fixed = {**chosen, "text": text["suggestion"], "accent": problems["Buttons against the background"]["suggestion"]}
    assert brand.contrast_report(brand.complete(fixed), fixed) == []
    # Worked-out colours (muted, links, button text) are made readable rather than reported.
    everything = brand.complete(fixed)
    assert brand.contrast(everything["muted"], "#FFFFFF") >= 4.5
    assert brand.contrast(everything["accent-text"], "#FFFFFF") >= 4.5


def test_themes_from_before_keep_their_own_dark_colours() -> None:
    old = {
        "colors": {
            "light": {"bg": "#F4EFE6", "text": "#1E2430", "accent": "#A34D26", "muted": "#5F6673"},
            "dark": {"bg": "#141B2D", "text": "#E8E6E1", "accent": "#E08A5F", "muted": "#A3ABBA"},
        }
    }
    saved = normalise_theme(old)
    assert saved["darkMode"] == "custom" and saved["colors"]["dark"]["bg"] == "#141B2D"
    css = theme_css(saved)
    assert "--ps-bg: #141B2D;" in css and "--ps-muted: #5F6673;" in css
    # A new brand: dark is made, and nothing is stored for it.
    new = normalise_theme({"colors": {"light": {"bg": "#FFFFFF", "text": "#111111", "accent": "#1F5FBF"}}})
    assert new["darkMode"] == "auto" and new["colors"]["dark"] == {}
    made = color_sets(new)["dark"]
    assert f"--ps-bg: {made['bg']};" in theme_css(new)
    # Adjusting one dark colour keeps the rest made.
    adjusted = normalise_theme(
        {**new, "darkMode": "custom", "colors": {**new["colors"], "dark": {"accent": "#FF9900"}}}
    )
    sets = color_sets(adjusted)
    assert sets["dark"]["accent"] == "#FF9900" and sets["dark"]["bg"] == made["bg"]


def test_brand_tokens_are_checked() -> None:
    saved = normalise_theme(
        {
            "colors": {"light": {"accent-2": "#0F8A7E", "accent": "url(x)"}},
            "buttons": "pill",
            "logo": {"main": "media/med_abc.webp", "dark": "../../etc/passwd.png", "mark": "https://x.example/a.png"},
            "modeSwitch": "yes",
        }
    )
    assert saved["colors"]["light"]["accent-2"] == "#0F8A7E" and saved["colors"]["light"]["accent"] == "#A34D26"
    assert saved["logo"] == {"main": "media/med_abc.webp"}
    assert saved["modeSwitch"] is True and saved["buttons"] == "pill"
    css = theme_css(saved)
    assert "--ps-button-radius: 999px;" in css and "--ps-accent-2: #0F8A7E;" in css
    assert "--ps-button-radius: 0px;" in theme_css({**saved, "buttons": "square"})


# --------------------------------------------------------------------------- the API and pages


def test_the_brand_screen_gets_both_modes_and_checks(client: TestClient, site_id: str) -> None:
    got = client.get(f"/api/v1/sites/{site_id}/theme").json()
    assert {"theme", "fonts", "presets", "colors", "contrast"} <= set(got)
    assert {p["id"] for p in got["presets"]} >= {"clay", "harbour", "graphite"}
    assert set(got["colors"]["dark"]) >= {"bg", "text", "accent", "muted", "surface", "on-accent"}
    trial = {
        **got["theme"],
        "darkMode": "auto",
        "colors": {"light": {"bg": "#FFFFFF", "text": "#AAAAAA", "accent": "#2255AA"}},
    }
    checked = client.post(f"/api/v1/sites/{site_id}/theme/check", json={"value": trial}).json()
    assert [p["check"] for p in checked["contrast"]["light"]] == ["Text on the background"]
    assert checked["contrast"]["dark"] == []
    # Checking doesn't save.
    assert client.get(f"/api/v1/sites/{site_id}/theme").json()["theme"] == got["theme"]
    assert client.post("/api/v1/sites/site_aaaaaaaaaaaa/theme/check", json={"value": {}}).status_code == 404


def test_logo_switch_and_mark_on_the_published_site(client: TestClient, settings: Settings, site_id: str) -> None:
    main = _upload(client, site_id, "logo.png")
    dark = _upload(client, site_id, "logo-dark.png", "#F4EFE6")
    mark = _upload(client, site_id, "mark.png", "#A34D26")
    theme = client.get(f"/api/v1/sites/{site_id}/theme").json()["theme"]
    r = client.put(
        f"/api/v1/sites/{site_id}/theme", json={"value": {**theme, "logo": {"main": main, "dark": dark, "mark": mark}}}
    )
    assert r.status_code == 200 and r.json()["theme"]["logo"]["main"] == main

    preview = client.get(f"/api/v1/sites/{site_id}/preview/home").text
    assert f'class="ps-logo ps-logo--has-dark" src="/site/{site_id}/{main}"' in preview
    assert f'class="ps-logo ps-logo--dark" src="/site/{site_id}/{dark}"' in preview
    assert f'<link rel="icon" href="/site/{site_id}/{mark}">' in preview
    assert 'class="ps-mode" data-ps-mode hidden' in preview and "<script" not in preview  # no scripts in previews

    assert client.post(f"/api/v1/sites/{site_id}/publish").status_code == 200
    page = (settings.sites_dir / site_id / "public" / "index.html").read_text()
    head, body = page.split("</head>", 1)
    assert "localStorage.getItem('ps-mode')" in head  # the remembered choice, before drawing
    assert 'aria-label="Dark mode" aria-pressed="false"' in body and "localStorage.setItem('ps-mode'" in body
    assert f'src="./{main}"' in body and f'<link rel="icon" href="./{mark}">' in head
    assert (settings.sites_dir / site_id / "public" / main).is_file()

    # Switched off: no switch, no scripts for it.
    client.put(f"/api/v1/sites/{site_id}/theme", json={"value": {**theme, "modeSwitch": False}})
    client.post(f"/api/v1/sites/{site_id}/publish")
    page = (settings.sites_dir / site_id / "public" / "index.html").read_text()
    assert "data-ps-mode" not in page and "ps-mode'" not in page
    assert f'src="./{main}"' not in page  # that theme has no logo either: the site's name shows


def test_templates_carry_the_brand_logo(client: TestClient, site_id: str) -> None:
    main = _upload(client, site_id, "logo.png")
    theme = client.get(f"/api/v1/sites/{site_id}/theme").json()["theme"]
    client.put(f"/api/v1/sites/{site_id}/theme", json={"value": {**theme, "logo": {"main": main}, "buttons": "pill"}})
    body = {"name": "Branded", "id": "com.example.templates.branded", "version": "1.0.0", "license": "MIT"}
    r = client.post(f"/api/v1/sites/{site_id}/export", json=body)
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        data = json.loads(zf.read("template.json"))
        assert f"assets/{main}" in zf.namelist()
    assert data["theme"]["logo"] == {"main": f"assets/{main}"} and data["theme"]["buttons"] == "pill"
    up = client.post("/api/v1/templates/upload", files={"file": ("b.zip", r.content, "application/zip")})
    assert up.status_code == 201, up.text
    new = client.post("/api/v1/sites", json={"template": up.json()["template"]["id"]}).json()["id"]
    assert client.get(f"/api/v1/sites/{new}/theme").json()["theme"]["logo"] == {"main": f"assets/{main}"}
    preview = client.get(f"/api/v1/sites/{new}/preview/home").text
    assert f'class="ps-logo" src="/site/{new}/assets/{main}"' in preview


def test_every_footer_can_show_a_logo(client: TestClient, site_id: str) -> None:
    """The brand's logo takes the place of the site's name in the footer, and a footer can have its own."""
    page = client.get(f"/api/v1/sites/{site_id}/pages/home").json()
    section = next(s for s in page["sections"] if s["component"] == "core/footer")

    def drawn(variant: str, logo: str = "") -> str:
        body = {"page": "home", "sections": [{**section, "variant": variant, "values": {"logo": logo}}]}
        html = client.post(f"/api/v1/sites/{site_id}/preview", json=body).text
        return html.split('class="foot__name">', 1)[1].split("</p>", 1)[0]

    for variant in ("standard", "columns"):
        assert drawn(variant) == "Lumen"
    main, own = _upload(client, site_id, "logo.png"), _upload(client, site_id, "footer.png", "#A34D26")
    theme = client.get(f"/api/v1/sites/{site_id}/theme").json()["theme"]
    client.put(f"/api/v1/sites/{site_id}/theme", json={"value": {**theme, "logo": {"main": main}}})
    for variant in ("standard", "columns"):
        assert f"/{main}" in drawn(variant) and "Lumen" not in re.sub(r'alt="[^"]*"', "", drawn(variant))
        assert f"/{own}" in drawn(variant, own) and f"/{main}" not in drawn(variant, own)


def test_sharp_footers_in_use_get_the_logo_field(tmp_path: Path) -> None:
    """The copy a site keeps of the Sharp footer (0.2.0) becomes the one the template has now."""
    root = Path(__file__).resolve().parents[2]
    now_ = next(
        c
        for c in json.loads((root / "starter-templates/sharp/template.json").read_text(encoding="utf-8"))["components"]
        if c["id"] == "sharp/footer"
    )
    old = json.loads(json.dumps(now_))
    old["version"] = "1.0.0"
    old["fields"] = old["fields"][1:]
    start, end = old["html"].index("{{#if logo}}"), old["html"].index("</p>")
    old["html"] = old["html"][:start] + "{{#if brand.logo}}{{> logo}}{{else}}{{site.name}}{{/if}}" + old["html"][end:]
    conn = sqlite3.connect(tmp_path / "s.db")
    conn.execute("CREATE TABLE components (id TEXT, version TEXT, source TEXT, definition TEXT)")
    conn.execute(
        "INSERT INTO components VALUES (?, ?, 'template', ?)",
        ("sharp/footer", "1.0.0", json.dumps(old, ensure_ascii=False)),
    )
    sql = (root / "server/studioapps/pages/migrations/014_sharp_footer_logo.sql").read_text(encoding="utf-8")
    for _ in range(2):  # the second time changes nothing
        conn.executescript(sql)
    version, definition = conn.execute("SELECT version, definition FROM components").fetchone()
    conn.close()
    assert version == "1.1.0" and json.loads(definition) == now_
