import pytest

from studioapps.pages.render.fields import FieldError, check_fields, prepare, safe_url
from studioapps.pages.render.placeholders import Markup


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://example.com/a", "https://example.com/a"),
        ("mailto:hi@example.com", "mailto:hi@example.com"),
        ("/about", "/about"),
        ("#start", "#start"),
        ("assets/hero.webp", "assets/hero.webp"),
        ("javascript:alert(1)", ""),
        ("JavaScript:alert(1)", ""),
        ("java\tscript:alert(1)", ""),
        ("data:text/html,<script>", ""),
        ("vbscript:x", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_safe_url(url: object, expected: str) -> None:
    assert safe_url(url) == expected


def test_markdown_is_rendered_and_sanitised() -> None:
    raw = "**hi** <script>x</script> [l](javascript:x)"
    out = prepare([{"key": "b", "type": "markdown"}], {"b": raw})["b"]
    assert isinstance(out, Markup)
    assert "<strong>hi</strong>" in out
    assert "<script" not in out
    assert 'href="javascript' not in out  # left as plain text, never a link


def test_richtext_keeps_writing_and_drops_the_rest() -> None:
    raw = '<p onclick="x">Hi <em>there</em><img src="x" onerror="y"><iframe src="z"></iframe></p>'
    out = prepare([{"key": "r", "type": "richtext"}], {"r": raw})["r"]
    assert "<em>there</em>" in out
    assert "onclick" not in out and "onerror" not in out and "<iframe" not in out


def test_defaults_selects_lists_and_unknown_keys() -> None:
    fields = [
        {"key": "h", "type": "text", "default": "Hello"},
        {"key": "align", "type": "select", "options": ["left", "center"]},
        {"key": "items", "type": "list", "max": 2, "fields": [{"key": "link", "type": "link"}]},
        {"key": "on", "type": "toggle"},
    ]
    out = prepare(
        fields,
        {
            "align": "sideways",
            "items": [{"link": "javascript:x"}, {"link": "/a"}, {"link": "/b"}],
            "extra": 1,
        },
    )
    assert out == {"h": "Hello", "align": "left", "items": [{"link": ""}, {"link": "/a"}], "on": False}


def test_urls_go_through_the_resolver() -> None:
    out = prepare([{"key": "i", "type": "image"}], {"i": "assets/a.webp"}, lambda u: "/site/x/" + u)
    assert out["i"] == "/site/x/assets/a.webp"


@pytest.mark.parametrize(
    "fields",
    [
        "nope",
        [{"key": "a b", "type": "text"}],
        [{"key": "a", "type": "html"}],
        [{"key": "a", "type": "text"}, {"key": "a", "type": "text"}],
        [{"key": "s", "type": "select"}],
        [{"key": "l", "type": "list", "fields": [{"key": "x", "type": "bad"}]}],
    ],
)
def test_bad_field_schemas(fields: object) -> None:
    with pytest.raises(FieldError):
        check_fields(fields)
