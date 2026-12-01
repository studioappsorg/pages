import pytest

from studioapps.pages.render.placeholders import Markup, TemplateError, render, validate


def test_values_are_escaped() -> None:
    assert render("<h1>{{title}}</h1>", {"title": '<script>alert("x")</script>'}) == (
        "<h1>&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;</h1>"
    )


def test_attribute_quotes_are_escaped() -> None:
    assert render('<a href="{{u}}">', {"u": '" onmouseover="x'}) == '<a href="&quot; onmouseover=&quot;x">'


def test_markup_is_written_as_it_is() -> None:
    assert render("{{body}}", {"body": Markup("<p>Hi</p>")}) == "<p>Hi</p>"


def test_dotted_paths_and_missing_values() -> None:
    values = {"globals": {"siteName": "Lumen"}}
    assert render("{{globals.siteName}}|{{globals.nope}}|{{nope.deeper}}", values) == "Lumen||"


def test_if_else_and_unless() -> None:
    src = "{{#if a}}yes{{else}}no{{/if}}/{{#unless a}}u{{/unless}}"
    assert render(src, {"a": "x"}) == "yes/"
    assert render(src, {"a": "  "}) == "no/u"
    assert render(src, {"a": []}) == "no/u"


def test_each_with_position_and_outer_lookup() -> None:
    src = "{{#each items}}{{@number}}.{{name}}@{{site}}{{#unless @last}},{{/unless}}{{else}}none{{/each}}"
    assert render(src, {"site": "S", "items": [{"name": "a"}, {"name": "b"}]}) == "1.a@S,2.b@S"
    assert render(src, {"items": []}) == "none"


def test_each_over_plain_values_uses_this() -> None:
    assert render("{{#each tags}}[{{this}}]{{/each}}", {"tags": ["x", "<y>"]}) == "[x][&lt;y&gt;]"


def test_nested_blocks() -> None:
    src = "{{#each cards}}{{#if link}}<a href='{{link}}'>{{title}}</a>{{else}}{{title}}{{/if}}{{/each}}"
    out = render(src, {"cards": [{"title": "A", "link": "/a"}, {"title": "B"}]})
    assert out == "<a href='/a'>A</a>B"


def test_comments_are_dropped() -> None:
    assert render("a{{! note }}b", {}) == "ab"


@pytest.mark.parametrize(
    "bad",
    [
        "{{{raw}}}",
        "{{#if a}}open",
        "{{/if}}",
        "{{#each a}}{{/if}}",
        "{{#with a}}{{/with}}",
        "{{a b}}",
        "{{lookup 'x'}}",
        "{{a}",
        "text {{ and more",
        "{{else}}",
        "{{#if a}}{{else}}{{else}}{{/if}}",
    ],
)
def test_bad_templates_are_rejected(bad: str) -> None:
    with pytest.raises(TemplateError):
        validate(bad)


def test_error_says_which_line() -> None:
    with pytest.raises(TemplateError, match="line 3"):
        validate("a\nb\n{{#if x}}")
