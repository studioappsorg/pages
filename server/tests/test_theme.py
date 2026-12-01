from studioapps.pages.render.brand import on_color
from studioapps.pages.render.theme import theme_css


def test_theme_tokens_become_variables() -> None:
    theme = {"colors": {"light": {"accent": "#123456"}}, "radius": "8px", "fonts": {"heading": "Lora"}}
    css = theme_css(theme)
    assert "--ps-accent: #123456;" in css
    assert "--ps-radius: 8px;" in css
    assert '"Lora", "Iowan Old Style"' in css
    assert "prefers-color-scheme: dark" in css


def test_bad_tokens_fall_back_and_cannot_inject() -> None:
    css = theme_css(
        {
            "colors": {"light": {"accent": "red;} body{display:none"}},
            "radius": "1px; background:url(x)",
            "fonts": {"body": 'x"; } * { color: red'},
            "maxWidth": "expression(alert(1))",
        }
    )
    assert "display:none" not in css and "url(" not in css and "expression" not in css
    assert "color: red" not in css


def test_text_on_accent_is_readable() -> None:
    assert on_color("#A34D26") == "#ffffff"
    assert on_color("#F0C060") == "#14161c"
