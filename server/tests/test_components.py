import pytest

from studioapps.pages.config import Settings
from studioapps.pages.render.components import ComponentError, load_core, parse_component


def test_core_library_loads(settings: Settings) -> None:
    lib = load_core(settings.components_dir)
    ids = {c.id for c in lib.all()}
    assert {
        "core/nav",
        "core/hero",
        "core/text",
        "core/image-text",
        "core/cards-grid",
        "core/cta",
        "core/footer",
    } <= ids


def _component(**changes: object) -> dict[str, object]:
    base: dict[str, object] = {"id": "x/y", "version": "1.0.0", "fields": [], "html": "<p>{{a}}</p>"}
    base["css"] = ""
    return base | changes


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "nope"},
        {"version": "1"},
        {"html": ""},
        {"html": "{{#if a}}"},
        {"css": "</style><script>"},
        {"placement": "sidebar"},
        {"variants": ["Bad Name"]},
        {"fields": [{"key": "a", "type": "nope"}]},
    ],
)
def test_bad_components_are_rejected(changes: dict[str, object]) -> None:
    with pytest.raises(ComponentError):
        parse_component(_component(**changes), "template")


def test_good_component() -> None:
    c = parse_component(_component(placement="footer"), "template")
    assert c.css_class == "ps-c-x-y" and c.placement == "footer"
