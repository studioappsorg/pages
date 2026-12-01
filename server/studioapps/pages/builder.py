"""The section builder's HTML: a layout as plain HTML the visual builder can show and edit, and back.

A layout's template mixes HTML with placeholders (`{{heading}}`, `{{#if image}}…{{/if}}`,
`{{#each items}}…{{/each}}`, `{{> buttons buttons}}`). The builder can't edit placeholders, so a
template is turned into ordinary HTML with the placeholders recorded as attributes, filled with
sample content so it looks like the section:

    data-psb-text="heading"          the element's content is the field (shown with a sample)
    data-psb-a-src="image"           an attribute is a field (src="{{image}}")
    data-psb-t-class="cards--{columns}"   an attribute made of fixed text and fields
    data-psb-each="items"            the element is repeated for each item of a list field
    data-psb-if="image video"        shown only when every one of these fields has a value
    data-psb-unless="video"          shown only when none of these has a value
    <ps-element name="buttons" value="buttons">   an element (buttons, logo, menu, mode, icon)

`to_builder` turns a template into this, and `from_builder` turns what the builder saved back into
a template. A template that uses placeholders in ways that can't be shown like this (a condition
that starts in one element and ends in another, a repeated part made of two elements side by side)
can't be opened in the builder: `Unsupported` says why, and its files can still be edited by hand
through a pack.

Styles come from the builder as rules on generated ids (`#i3k9`); they become classes (`b-i3k9`),
so a section can appear many times on a page. Only those rules are kept, and they must follow the
brand rule like any pack's.
"""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from .render import placeholders as ph
from .render.placeholders import ELEMENTS, Markup, TemplateError

VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"})
_OPEN, _CLOSE = "", ""
_MARK = re.compile(f"{_OPEN}(\\d+){_CLOSE}")
_FIELD_REF = re.compile(r"\{([A-Za-z_@][A-Za-z0-9_.]*)\}")
_GJS_RULE = re.compile(r"^#([A-Za-z][\w-]*)(:hover|:focus|:focus-visible|:active)?$")
CONTEXT = frozenset(
    {
        "globals",
        "site",
        "brand",
        "page",
        "nav",
        "home",
        "year",
        "item",
        "preview",
        "sectionId",
        "formAction",
        "searchSite",
    }
)
"""Names a layout may use besides its own fields: site values, the brand, the page, the menu, the
year, the item on an item page, and whether it's the editor's preview."""


class Unsupported(ValueError):
    """The template can't be shown in the builder (it can still be edited as files)."""


class BuilderError(ValueError):
    """What the builder sent can't be saved; `problems` says why, in words for the owner."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


# --------------------------------------------------------------------------- a small tree


@dataclass(slots=True)
class Node:
    tag: str
    attrs: list[tuple[str, str]] = field(default_factory=list)
    children: list[Node | str] = field(default_factory=list)

    def get(self, name: str) -> str | None:
        for k, v in self.attrs:
            if k == name:
                return v
        return None

    def set(self, name: str, value: str) -> None:
        for i, (k, _) in enumerate(self.attrs):
            if k == name:
                self.attrs[i] = (name, value)
                return
        self.attrs.append((name, value))

    def drop(self, name: str) -> None:
        self.attrs = [(k, v) for k, v in self.attrs if k != name]


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, [(k, v if v is not None else "") for k, v in attrs])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(Node(tag, [(k, v if v is not None else "") for k, v in attrs]))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse_html(source: str) -> Node:
    p = _Builder()
    p.feed(source)
    p.close()
    return p.root


def _attrs(node: Node) -> str:
    return "".join(
        f' {k}="{html.escape(v, quote=True)}"' if v != "" or k in ("alt",) else f" {k}" for k, v in node.attrs
    )


def serialise(nodes: Sequence[Node | str]) -> str:
    out: list[str] = []
    for n in nodes:
        if isinstance(n, str):
            out.append(html.escape(n, quote=False))
        elif n.tag in VOID:
            out.append(f"<{n.tag}{_attrs(n)}>")
        else:
            out.append(f"<{n.tag}{_attrs(n)}>{serialise(n.children)}</{n.tag}>")
    return "".join(out)


# --------------------------------------------------------------------------- template → builder


@dataclass(slots=True)
class _Tag:
    kind: str  # value, element, open, else, close
    path: str | None = None
    block: str | None = None  # if, unless, each
    name: str | None = None
    literal: str | None = None


def _flatten(nodes: Sequence[Any], tags: list[_Tag], out: list[str]) -> None:
    def mark(tag: _Tag) -> None:
        tags.append(tag)
        out.append(f"{_OPEN}{len(tags) - 1}{_CLOSE}")

    for node in nodes:
        if isinstance(node, ph._Text):
            out.append(node.text)
        elif isinstance(node, ph._Value):
            mark(_Tag("value", node.path))
        elif isinstance(node, ph._Element):
            mark(_Tag("element", node.path, name=node.name, literal=node.literal))
        else:
            mark(_Tag("open", node.path, node.kind))
            _flatten(node.body, tags, out)
            if node.otherwise:
                mark(_Tag("else", node.path, node.kind))
                _flatten(node.otherwise, tags, out)
            mark(_Tag("close", node.path, node.kind))


def _source(tag: _Tag) -> str:
    """A placeholder as it was written."""
    if tag.kind == "value":
        return "{{" + (tag.path or "") + "}}"
    if tag.kind == "element":
        arg = f" '{tag.literal}'" if tag.literal is not None else f" {tag.path}" if tag.path else ""
        return "{{> " + (tag.name or "") + arg + "}}"
    if tag.kind == "open":
        return "{{#" + (tag.block or "") + " " + (tag.path or "") + "}}"
    if tag.kind == "else":
        return "{{else}}"
    return "{{/" + (tag.block or "") + "}}"


class _Scope:
    """Sample values, looked up as the renderer would (the current item first, then outwards)."""

    def __init__(self, values: Mapping[str, Any]) -> None:
        self.frames: list[Any] = [values]

    def lookup(self, path: str) -> Any:
        if path.startswith("@"):
            return {"@index": 0, "@number": 1, "@first": True, "@last": False}.get(path)
        if path == "this":
            return self.frames[-1]
        first, *rest = path.split(".")
        for frame in reversed(self.frames):
            if isinstance(frame, Mapping) and first in frame:
                value = frame[first]
                break
        else:
            return None
        for part in rest:
            value = value.get(part) if isinstance(value, Mapping) else None
        return value

    def merged(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for frame in self.frames:
            if isinstance(frame, Mapping):
                out.update(frame)
        return out


def _shown(value: Any) -> str:
    """A sample value as HTML for the canvas."""
    if isinstance(value, Markup):
        return str(value)
    if value is None or isinstance(value, Mapping | list | tuple):
        return ""
    if isinstance(value, bool):
        return "true" if value else ""
    return html.escape(str(value), quote=False)


@dataclass(slots=True)
class _Item:
    kind: str  # node, text, tag
    node: Node | None = None
    text: str = ""
    tag: _Tag | None = None


def _items(children: list[Node | str], tags: list[_Tag]) -> list[_Item]:
    out: list[_Item] = []
    for child in children:
        if isinstance(child, Node):
            out.append(_Item("node", node=child))
            continue
        pos = 0
        for m in _MARK.finditer(child):
            if m.start() > pos:
                out.append(_Item("text", text=child[pos : m.start()]))
            out.append(_Item("tag", tag=tags[int(m.group(1))]))
            pos = m.end()
        if pos < len(child):
            out.append(_Item("text", text=child[pos:]))
    return out


class _ToBuilder:
    def __init__(self, tags: list[_Tag], values: Mapping[str, Any]) -> None:
        self.tags = tags
        self.scope = _Scope(values)

    def attrs(self, node: Node) -> None:
        kept: list[tuple[str, str]] = []
        extra: list[tuple[str, str]] = []
        for k, v in node.attrs:
            marks = list(_MARK.finditer(v))
            if not marks:
                kept.append((k, v))
                continue
            tags = [self.tags[int(m.group(1))] for m in marks]
            if len(marks) == 1 and tags[0].kind == "value" and marks[0].group(0) == v:
                path = tags[0].path or ""
                extra.append((f"data-psb-a-{k}", path))
                sample = self.scope.lookup(path)
                kept.append((k, "" if sample is None or isinstance(sample, Mapping | list) else str(sample)))
                continue
            template = _MARK.sub(lambda m: _source(self.tags[int(m.group(1))]), v)
            try:
                shown = html.unescape(ph.render(template, self.scope.merged()))
            except TemplateError as exc:
                raise Unsupported(f"the {k} of a <{node.tag}>: {exc}") from exc
            extra.append((f"data-psb-t-{k}", template))
            kept.append((k, shown))
        node.attrs = kept + extra

    def element(self, tag: _Tag) -> Node:
        attrs = [("name", tag.name or "")]
        if tag.literal is not None:
            attrs.append(("literal", tag.literal))
        elif tag.path:
            attrs.append(("value", tag.path))
        source = (
            "{{> "
            + (tag.name or "")
            + (f" '{tag.literal}'" if tag.literal else f" {tag.path}" if tag.path else "")
            + "}}"
        )
        node = Node("ps-element", attrs)
        preview = ph.render(source, self.scope.merged())
        node.children = list(parse_html(preview).children)
        return node

    def convert(self, node: Node) -> None:
        """Convert a node's children in place."""
        node.children = self.sequence(_items(node.children, self.tags), [])
        # An element that holds nothing but one field shows that field.
        real = [c for c in node.children if not (isinstance(c, str) and not c.strip())]
        if (
            len(real) == 1
            and isinstance(real[0], Node)
            and real[0].tag == "span"
            and [k for k, _ in real[0].attrs] == ["data-psb-wrap", "data-psb-text"]
            and node.tag != "#root"
            and node.get("data-psb-text") is None
        ):
            node.set("data-psb-text", real[0].get("data-psb-text") or "")
            node.children = real[0].children

    def sequence(self, items: list[_Item], conds: list[tuple[str, str]]) -> list[Node | str]:
        out: list[Node | str] = []
        i = 0
        while i < len(items):
            item = items[i]
            if item.kind == "text":
                if conds and item.text.strip():
                    out.append(self.wrap(Node("span", [("data-psb-wrap", "")], [item.text]), conds))
                elif not conds:
                    out.append(item.text)
                i += 1
                continue
            if item.kind == "node":
                n = item.node
                assert n is not None
                self.attrs(n)
                pushed = self.enter(conds)
                self.convert(n)
                self.leave(pushed)
                out.append(self.wrap(n, conds))
                i += 1
                continue
            tag = item.tag
            assert tag is not None
            if tag.kind == "value":
                span = Node("span", [("data-psb-wrap", ""), ("data-psb-text", tag.path or "")], [])
                pushed = self.enter(conds)
                span.children = list(parse_html(_shown(self.scope.lookup(tag.path or ""))).children)
                self.leave(pushed)
                out.append(self.wrap(span, conds))
                i += 1
                continue
            if tag.kind == "element":
                pushed = self.enter(conds)
                el = self.element(tag)
                self.leave(pushed)
                out.append(self.wrap(el, conds))
                i += 1
                continue
            if tag.kind != "open":
                raise Unsupported("a condition starts inside one element and ends inside another")
            # Find this block's {{else}} and its end, at this level.
            depth, j, middle = 0, i + 1, None
            while j < len(items):
                t = items[j].tag
                if t is not None and t.kind == "open":
                    depth += 1
                elif t is not None and t.kind == "close":
                    if depth == 0:
                        break
                    depth -= 1
                elif t is not None and t.kind == "else" and depth == 0:
                    middle = j
                j += 1
            else:
                raise Unsupported("a condition starts inside one element and ends inside another")
            body = items[i + 1 : middle if middle is not None else j]
            rest = items[middle + 1 : j] if middle is not None else []
            kind, path = tag.block or "if", tag.path or ""
            if kind == "each":
                parts = [x for x in body if not (x.kind == "text" and not x.text.strip())]
                if len(parts) != 1:
                    raise Unsupported(f"the part repeated for each of {path} isn't one element")
            out += self.sequence(body, [*conds, (kind, path)])
            if rest:
                other = "if" if kind == "unless" else "unless"
                out += self.sequence(rest, [*conds, (other, path)])
            i = j + 1
        return out

    def enter(self, conds: list[tuple[str, str]]) -> int:
        """Step into the first item of each list being repeated (for the samples)."""
        pushed = 0
        for kind, path in conds:
            if kind == "each":
                items = self.scope.lookup(path)
                self.scope.frames.append(items[0] if isinstance(items, list | tuple) and items else {})
                pushed += 1
        return pushed

    def leave(self, pushed: int) -> None:
        for _ in range(pushed):
            self.scope.frames.pop()

    @staticmethod
    def wrap(node: Node, conds: list[tuple[str, str]]) -> Node:
        if not conds:
            return node
        each = [p for k, p in conds if k == "each"]
        if len(each) > 1:
            raise Unsupported("a list is repeated inside another on the same element")
        if each:
            node.set("data-psb-each", each[0])
        for kind in ("if", "unless"):
            paths = [p for k, p in conds if k == kind]
            if paths:
                node.set(f"data-psb-{kind}", " ".join(dict.fromkeys(paths)))
        return node


def to_builder(template: str, values: Mapping[str, Any]) -> str:
    """A layout's template as builder HTML, filled with `values` (prepared sample content)."""
    try:
        tree = ph.parse(template)
    except TemplateError as exc:
        raise Unsupported(str(exc)) from exc
    tags: list[_Tag] = []
    flat: list[str] = []
    _flatten(tree, tags, flat)
    root = parse_html("".join(flat))
    _ToBuilder(tags, values).convert(root)
    return serialise(root.children)


# --------------------------------------------------------------------------- builder → template


@dataclass(slots=True)
class Contract:
    """The fields a layout may link to: the type's own (and the layout's extra ones)."""

    fields: Sequence[Mapping[str, Any]]

    def scope_fields(self, lists: list[str]) -> Sequence[Mapping[str, Any]]:
        fields = self.fields
        for key in lists:
            found = next((f for f in fields if f["key"] == key and f["type"] == "list"), None)
            fields = list(found.get("fields") or []) if found else []
        return fields

    def known(self, path: str, lists: list[str]) -> bool:
        first = path.split(".")[0]
        if first in CONTEXT or first in ("this", "@index", "@number", "@first", "@last"):
            return True
        # Inside a list the renderer makes (a collection's groups, an API's items), any name goes.
        fields = self.fields
        for key in lists:
            found = next((f for f in fields if f["key"] == key and f["type"] == "list"), None)
            if found is None:
                return True
            fields = list(found.get("fields") or [])
        for depth in range(len(lists), -1, -1):
            if any(f["key"] == first for f in self.scope_fields(lists[:depth])):
                return True
        # Fields made from others by the renderer (a collection's items and paging, an API's error,
        # the name of a category or tag page).
        derived = [f for f in self.fields if f["type"] in ("collection", "api")]
        if first == "archiveName" and any(f["type"] == "collection" for f in derived):
            return True
        return any(first.startswith(f["key"]) for f in derived)


_PATH_OK = re.compile(r"^(?:@(?:index|number|first|last)|this|[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)$")


class _FromBuilder:
    def __init__(self, contract: Contract) -> None:
        self.contract = contract
        self.problems: list[str] = []
        self.lists: list[str] = []

    def path(self, path: str, what: str) -> str:
        path = path.strip()
        if not _PATH_OK.match(path):
            self.problems.append(f"{what} is linked to “{path}”, which isn't a field name")
        elif not self.contract.known(path, self.lists):
            self.problems.append(f"{what} is linked to “{path}”, which isn't one of this section's fields")
        return path

    def attr_template(self, source: str, what: str) -> str:
        """An attribute written with placeholders, checked: its fields must be the section's."""
        try:
            tree = ph.parse(source)
        except TemplateError as exc:
            self.problems.append(f"{what}: {exc}")
            return ""

        def walk(nodes: Sequence[Any]) -> None:
            for node in nodes:
                if isinstance(node, ph._Value):
                    self.path(node.path, what)
                elif isinstance(node, ph._Element):
                    self.problems.append(f"{what} can't hold an element")
                elif isinstance(node, ph._Block):
                    self.path(node.path, what)
                    if node.kind == "each":
                        self.lists.append(node.path)
                    walk(node.body)
                    walk(node.otherwise)
                    if node.kind == "each":
                        self.lists.pop()

        walk(tree)
        return "".join(_attr(part) if i % 2 == 0 else part for i, part in enumerate(re.split(r"(\{\{.*?\}\})", source)))

    def text(self, text: str) -> str:
        # Fixed text: braces are written so they can't start a placeholder.
        return html.escape(text, quote=False).replace("{{", "&#123;&#123;").replace("}}", "&#125;&#125;")

    def nodes(self, nodes: Sequence[Node | str]) -> str:
        return "".join(self.text(n) if isinstance(n, str) else self.node(n) for n in nodes)

    def node(self, n: Node) -> str:
        what = f"a <{n.tag}>"
        each = n.get("data-psb-each")
        conds_if = (n.get("data-psb-if") or "").split()
        conds_unless = (n.get("data-psb-unless") or "").split()
        opening, closing = "", ""
        if each:
            each = self.path(each, what)
            opening += "{{#each " + each + "}}"
            closing = "{{/each}}" + closing
            self.lists.append(each)
        for p in conds_if:
            opening += "{{#if " + self.path(p, what) + "}}"
            closing = "{{/if}}" + closing
        for p in conds_unless:
            opening += "{{#unless " + self.path(p, what) + "}}"
            closing = "{{/unless}}" + closing
        try:
            body = self.inner(n)
        finally:
            if each:
                self.lists.pop()
        return opening + body + closing

    def inner(self, n: Node) -> str:
        if n.tag == "ps-element":
            name = n.get("name") or ""
            if name not in ELEMENTS:
                self.problems.append(f"“{name}” isn't an element")
                return ""
            literal, value = n.get("literal"), n.get("value")
            if literal is not None:
                if not re.fullmatch(r"[a-z0-9-]{1,40}", literal):
                    self.problems.append(f"the {name} element's “{literal}” isn't a name")
                    return ""
                return "{{> " + name + f" '{literal}'" + "}}"
            if value:
                return "{{> " + name + " " + self.path(value, f"the {name} element") + "}}"
            return "{{> " + name + "}}"
        what = f"a <{n.tag}>"
        if n.tag in ("img", "video", "source", "picture") and not n.get("data-psb-a-src") and n.tag != "picture":
            # A section can be used on any site, so its pictures come from its content.
            self.problems.append(
                f"{'A picture' if n.tag == 'img' else 'A video'} isn't linked to a field: choose one under Content"
            )
        bound: dict[str, str] = {}
        for k, v in n.attrs:
            if k.startswith("data-psb-a-") and v.strip():
                name = k[len("data-psb-a-") :]
                bound[name] = "{{" + self.path(v, f"the {name} of {what}") + "}}"
            elif k.startswith("data-psb-t-") and v.strip():
                name = k[len("data-psb-t-") :]
                bound[name] = self.attr_template(v, f"the {name} of {what}")
        attrs: list[tuple[str, str]] = []
        for k, v in n.attrs:
            if k.startswith("data-psb-") or k.startswith("data-gjs") or k == "contenteditable":
                continue
            attrs.append((k, bound.pop(k) if k in bound else _attr(v)))
        attrs += list(bound.items())
        text = n.get("data-psb-text")
        attr_html = "".join(f' {k}="{v}"' if v != "" or k == "alt" else f" {k}" for k, v in attrs)
        linked = text is not None and text.strip() != ""
        content = "{{" + self.path(text or "", what) + "}}" if linked else self.nodes(n.children)
        if n.tag in VOID:
            return f"<{n.tag}{attr_html}>"
        if n.tag == "span" and not attrs and n.get("data-psb-wrap") is not None:
            return content  # only there to hold a field or a condition, with nothing to style
        return f"<{n.tag}{attr_html}>{content}</{n.tag}>"


def _attr(value: str) -> str:
    """An attribute value as written in a template: quoted, and unable to start a placeholder."""
    return (
        value.replace("&", "&amp;").replace('"', "&quot;").replace("{{", "&#123;&#123;").replace("}}", "&#125;&#125;")
    )


def from_builder(source: str, contract: Contract) -> str:
    """The builder's HTML as a layout template. Raises BuilderError with every problem found."""
    root = parse_html(source)
    conv = _FromBuilder(contract)
    template = conv.nodes(root.children).strip()
    if conv.problems:
        raise BuilderError(list(dict.fromkeys(conv.problems)))
    try:
        ph.validate(template)
    except TemplateError as exc:
        raise BuilderError([str(exc)]) from exc
    return template


# --------------------------------------------------------------------------- styles


def _rules(css: str) -> list[tuple[str, str]]:
    """Top-level `(prelude, body)` pairs; bodies of at-rules keep their own rules."""
    out, depth, start, prelude = [], 0, 0, ""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                prelude, start = css[start:i].strip(), i + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append((prelude, css[start:i].strip()))
                start = i + 1
            elif depth < 0:
                return out
    return out


def builder_css(css: str) -> tuple[str, dict[str, str]]:
    """The builder's rules on generated ids, as rules on classes: `(css, {id: class})`. Anything
    else (rules on tags, the page, keyframes) is left out."""
    ids: dict[str, str] = {}

    def keep(rules: list[tuple[str, str]]) -> list[str]:
        lines = []
        for prelude, body in rules:
            if prelude.startswith("@media"):
                inner = keep(_rules(body))
                if inner:
                    lines.append(prelude + " {\n" + "\n".join("  " + x for x in inner) + "\n}")
                continue
            if prelude.startswith("@") or not body.strip():
                continue
            selectors = []
            for sel in (s.strip() for s in prelude.split(",")):
                m = _GJS_RULE.match(sel)
                if not m:
                    break
                cls = ids.setdefault(m.group(1), "b-" + m.group(1).lower()[:24])
                selectors.append("." + cls + (m.group(2) or ""))
            else:
                decls = "; ".join(d.strip() for d in body.split(";") if d.strip() and ":" in d)
                if decls:
                    lines.append(", ".join(selectors) + " { " + decls + "; }")
        return lines

    return "\n".join(keep(_rules(css))), ids


def apply_classes(source: str, ids: Mapping[str, str]) -> str:
    """Replace the generated ids the styles were on with their classes."""
    root = parse_html(source)

    def walk(nodes: list[Node | str]) -> None:
        for n in nodes:
            if isinstance(n, str):
                continue
            ident = n.get("id")
            if ident is not None and ident in ids:
                n.drop("id")
                cls = (n.get("class") or "").split()
                n.set("class", " ".join([*cls, ids[ident]]))
            elif ident is not None and re.fullmatch(r"i[a-z0-9]{2,8}(-\d+)?", ident):
                n.drop("id")  # an id the builder made, with no styles on it
            walk(n.children)

    walk(root.children)
    return serialise(root.children)
