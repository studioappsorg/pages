"""The brand's style settings, the Studio brands and the sections that show them."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from studioapps.pages.config import Settings
from studioapps.pages.render.brand import PRESETS
from studioapps.pages.render.components import load_core, sample_values
from studioapps.pages.render.placeholders import render
from studioapps.pages.render.theme import STYLE_CHOICES, normalise_theme, style, theme_css

CORE = Path(__file__).resolve().parents[2] / "core-sections"


def test_a_brand_without_style_settings_looks_as_it_did() -> None:
    css = theme_css({})
    assert "--ps-heading-weight: 600; --ps-heading-tracking: -0.015em; --ps-label: var(--ps-accent-text);" in css
    assert "--ps-card-bg: var(--ps-surface); --ps-card-border: var(--ps-border);" in css
    assert "--ps-image-radius: var(--ps-radius);" in css and "--ps-icon-radius: 50%;" in css
    assert "\n.ps-feature {" not in css and ".ps-eyebrow { display: none" not in css
    assert style({}) == {k: v[0] for k, v in STYLE_CHOICES.items()}


def test_unknown_style_values_fall_back() -> None:
    saved = normalise_theme({"style": {"cards": "glass", "headings": "heavy", "extra": "x"}})
    assert (
        saved["style"]["cards"] == "outlined"
        and saved["style"]["headings"] == "heavy"
        and "extra" not in saved["style"]
    )


def test_each_setting_changes_the_page() -> None:
    css = theme_css({"style": {"headings": "heavy", "tracking": "tighter", "labels": "off", "cards": "filled",
                               "images": "rounded", "icons": "neutral"}})  # fmt: skip
    assert "--ps-heading-weight: 800; --ps-heading-tracking: -0.045em;" in css
    assert ".ps-eyebrow { display: none; }" in css
    assert "--ps-card-border: transparent;" in css and "--ps-image-radius: calc(var(--ps-radius) * 1.6);" in css
    assert "--ps-icon-bg: var(--ps-bg); --ps-icon-fg: var(--ps-text);" in css


def test_labels_in_the_second_accent_are_readable_in_both_modes() -> None:
    from studioapps.pages.render.brand import contrast

    theme = {"colors": {"light": {"bg": "#FFFFFF", "text": "#111111", "accent": "#111111", "accent-2": "#9DB2FF"}},
             "style": {"labels": "second"}}  # fmt: skip
    css = theme_css(theme)
    light = css.split(":root { --ps-label-2: ")[1][:7]
    assert contrast(light, "#FFFFFF") >= 4.5  # the pale blue was darkened to read on white


def test_dark_feature_sections_take_the_dark_colours() -> None:
    css = theme_css({"style": {"feature": "dark"}})
    feature = css.split(".ps-feature {")[-1]
    assert "color-scheme: dark" in feature and "radial-gradient" in feature and "--ps-bg: #" in feature
    # The style variables are worked out again inside, from the dark colours.
    assert ":root, .ps-feature {" in css
    hero = (CORE / "hero" / "section.html").read_text()
    assert (
        '<section class="hero ps-feature">' in hero
        and "cta__band ps-feature" in (CORE / "cta" / "section.html").read_text()
    )


def test_the_studio_brands_come_first_and_set_every_style() -> None:
    assert [p["id"] for p in PRESETS[:3]] == ["studio-ink", "studio-mono", "studio-stone"]
    for preset in PRESETS:
        assert set(preset["style"]) == set(STYLE_CHOICES)
        assert style(preset) == preset["style"]
    ink = PRESETS[0]
    assert ink["style"]["feature"] == "dark" and ink["fonts"] == {"heading": "Manrope", "body": "Inter"}


def test_a_near_black_accent_turns_near_white_in_dark_mode() -> None:
    from studioapps.pages.render.brand import complete, dark_from

    dark = complete(dark_from({"bg": "#FFFFFF", "text": "#0E1014", "accent": "#0E1014"}))
    assert dark["accent"] == dark["text"]


def test_the_new_section_types_render_every_layout() -> None:
    lib = load_core(CORE)
    for type_id, marks in {
        "core/stats": ["[120+]", "Clients we look after", "<dl"],
        "core/team": ["[Name]", "[Role]", "team__photo--empty"],
        "core/testimonials": ["[Client name]", "<blockquote", "<figcaption"],
        "core/logos": ["Trusted by businesses like yours", "logos__name", "logos--grey"],
    }.items():
        component = lib.get(type_id)
        assert component is not None
        values = sample_values(component)
        for variation in component.variations:
            out = render(variation.html, values)
            assert all(m in out for m in marks), (type_id, variation.id)


def test_a_studio_page_publishes(client: TestClient, settings: Settings, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    home = next(p for p in client.get(f"{api}/pages").json() if p["slug"] == "/")
    for type_id in ("core/stats", "core/team", "core/testimonials", "core/logos"):
        reply = client.post(f"{api}/pages/{home['id']}/sections", json={"component": type_id})
        assert reply.status_code == 201, reply.text
        assert reply.json()["values"]  # starts with its sample content
    theme = client.get(f"{api}/theme").json()["theme"]
    ink = PRESETS[0]
    theme.update({"colors": {"light": dict(ink["colors"]), "dark": {}}, "style": ink["style"], "radius": ink["radius"]})
    assert client.put(f"{api}/theme", json={"value": theme}).json()["theme"]["style"] == ink["style"]
    assert client.post(f"{api}/publish").status_code == 200
    page = (settings.sites_dir / site_id / "public" / "index.html").read_text()
    assert "ps-c-core-stats" in page and "ps-c-core-logos" in page and "\n.ps-feature {" in page


def test_how_sections_enter() -> None:
    from studioapps.pages.render.theme import motion, reveal

    assert motion({}) == "none" and not reveal({})
    assert motion({"reveal": True}) == "rise" and reveal({"reveal": True})  # the older on/off setting
    assert motion({"style": {"motion": "slide"}}) == "slide"
    assert motion({"style": {"motion": "spin"}}) == "none"


def test_the_entrance_reaches_the_page(client: TestClient, settings: Settings, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    theme = client.get(f"{api}/theme").json()["theme"]
    theme["style"]["motion"] = "fade"
    client.put(f"{api}/theme", json={"value": theme})
    client.post(f"{api}/publish")
    page = (settings.sites_dir / site_id / "public" / "index.html").read_text()
    assert '<html lang="en" data-ps-motion="fade">' in page and "/_ps/reveal.js" in page


def test_reading_time() -> None:
    from studioapps.pages.render.items import reading_time

    assert reading_time("") == "" and reading_time("word " * 50) == "1 min read"
    assert reading_time("word " * 1000) == "5 min read"


def test_the_polish_3_layouts_are_there() -> None:
    lib = load_core(CORE)
    want = {
        "core/cards-grid": {"chips", "numbered", "bento", "details", "image-beside"},
        "core/feature-list": {"ticks", "centered"},
        "core/hero": {"wide"},
        "core/page-header": {"buttons", "split"},
        "core/faq": {"centred"},
        "core/footer": {"columns"},
        "core/plan-cards": {"switch"},
        "core/article": {"beside", "banner", "image-below"},
        "core/post-list": {"text"},
    }
    for type_id, layouts in want.items():
        component = lib.get(type_id)
        assert component is not None and layouts <= {v.id for v in component.variations}, type_id
    plans = lib.get("core/plan-cards")
    assert plans is not None
    switch = render(plans.variation("switch").html, {
        "plans": [{"name": "A", "price": "$9", "period": "/month", "yearly": "$90"}, {"name": "B", "price": "$5"}],
        "monthlyLabel": "Monthly", "yearlyLabel": "Yearly", "yearlyPeriod": "/year",
    })  # fmt: skip
    assert 'x-show="perYear"' in switch and "$90" in switch and switch.count("plans__price") == 3
