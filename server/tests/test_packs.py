import io
import json
import sqlite3
import zipfile
from typing import Any

from fastapi.testclient import TestClient

from studioapps.pages import auth
from studioapps.pages.config import Settings
from studioapps.pages.packs import brand_problems

TEAM_HTML = (
    '<section class="team"><h2>{{heading}}</h2>{{#each people}}<p class="team__name">{{name}}</p>{{/each}}</section>'
)
TABS_HTML = '<section class="team" x-data="{ open: false }" onclick="steal()"><button @click="open = !open">{{heading}}</button><script>evil()</script><div x-show="open">{{#each people}}<p>{{name}}</p>{{/each}}</div></section>'


def _pack(version: str = "1.0.0", **extra_files: str) -> bytes:
    files: dict[str, Any] = {
        "pack.json": {"format": "studiopack/1", "id": "com.example.packs.team", "name": "Team pack", "version": version,
                      "author": {"name": "Acme"}, "license": "MIT", "description": "People and a hero."},
        # A new type with two layouts, one of them interactive (Alpine and a script).
        "team/type.json": {"id": "acme/team", "version": "1.0.0", "name": "Team", "category": "Content", "icon": "users",
                           "fields": [{"key": "heading", "type": "text", "default": "Our team"},
                                      {"key": "people", "type": "list", "fields": [{"key": "name", "type": "text"}]}],
                           "variations": ["grid", "reveal"]},
        "team/section.html": TEAM_HTML,
        "team/section.css": "& .team { padding: var(--ps-space-l); color: var(--ps-text); }",
        "team/variations/grid/variation.json": {"name": "Grid"},
        "team/variations/reveal/variation.json": {"name": "Click to reveal", "requires": ["alpine"]},
        "team/variations/reveal/section.html": TABS_HTML,
        "team/variations/reveal/section.js": "el.dataset.ready = 'yes';",
        # More layouts for the Hero: one fine, one with a fixed colour, one unsafe, one clashing.
        "hero/type.json": {"extends": "core/hero"},
        "hero/variations/split-photo/variation.json": {"name": "Split photo"},
        "hero/variations/split-photo/section.css": "& .hero__inner { grid-template-columns: 1fr 1fr; gap: var(--ps-space-m); }\n& .hero { box-shadow: 0 1px 2px rgb(0 0 0 / .1); }",
        "hero/variations/loud/variation.json": {"name": "Loud"},
        "hero/variations/loud/section.css": "& .hero { padding: 1rem; }\n& .hero__heading { color: #ff0066; font-family: Comic Sans MS; }",
        "hero/variations/tracker/variation.json": {"name": "Tracker"},
        "hero/variations/tracker/section.css": "& .hero { background: url(https://evil.example/pixel.gif); }",
        "hero/variations/cover/variation.json": {"name": "Not mine"},
    }  # fmt: skip
    files.update(extra_files)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content if isinstance(content, str) else json.dumps(content))
    return buf.getvalue()


def _upload(client: TestClient, data: bytes) -> dict[str, Any]:
    r = client.post("/api/v1/packs/upload", files={"file": ("pack.zip", data, "application/zip")})
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _install(client: TestClient, data: bytes, approve: bool) -> dict[str, Any]:
    review = _upload(client, data)
    r = client.post(f"/api/v1/packs/pending/{review['token']}/install", json={"approve_scripts": approve})
    assert r.status_code == 200, r.text
    return review


def _home(client: TestClient, site_id: str) -> str:
    return next(p["id"] for p in client.get(f"/api/v1/sites/{site_id}/pages").json() if p["slug"] == "/")  # type: ignore[no-any-return]


def _components(client: TestClient, site_id: str) -> dict[str, Any]:
    return {c["id"]: c for c in client.get(f"/api/v1/sites/{site_id}/components").json()}


# --------------------------------------------------------------------------- the brand rule


def test_the_brand_rule() -> None:
    assert (
        brand_problems(
            "& .a { color: var(--ps-text); background: color-mix(in oklab, var(--ps-accent) 20%, transparent); }"
        )
        == []
    )
    assert brand_problems("& .a { box-shadow: 0 1px 2px rgb(0 0 0 / .06), 0 24px 48px -24px rgb(0 0 0 / .28); }") == []
    assert brand_problems("& pre { font: 0.95rem/1.6 ui-monospace, Menlo, monospace; }") == []
    found = brand_problems("& .a {\n  color: #f00;\n  background: white;\n  border: 1px solid rgb(10 20 30);\n"
                           "  font-family: Georgia; font-size: 14px; text-shadow: 0 0 2px hsl(200 50% 50%); }")  # fmt: skip
    assert found == [
        "line 2: color: a fixed colour (#f00)", "line 3: background: a fixed colour (white)",
        "line 4: border: a fixed colour (rgb())", "line 5: font-family: use var(--ps-font-heading) or var(--ps-font-body)",
        "line 5: font-size: use var(--ps-step-…), em or rem, not px or pt", "line 5: text-shadow: a fixed colour (hsl())",
    ]  # fmt: skip


def test_the_built_in_sections_follow_the_brand_rule() -> None:
    from pathlib import Path

    for css in (Path(__file__).resolve().parents[2] / "core-sections").rglob("section.css"):
        assert brand_problems(css.read_text()) == [], css


# --------------------------------------------------------------------------- installing


def test_a_pack_is_reviewed_then_installed_without_its_scripts(client: TestClient, site_id: str) -> None:
    review = _upload(client, _pack())
    assert review["pack"]["id"] == "com.example.packs.team" and review["installed"] is None
    removed = " ".join(review["report"]["removed"])
    assert (
        "core/hero.loud: left out, it doesn't follow the brand (line 2: color: a fixed colour (#ff0066); line 2: font-family"
        in removed
    )
    assert "core/hero.tracker: left out, its CSS" in removed
    assert "core/hero already has a layout called cover" in " ".join(review["report"]["warnings"])
    assert [s["layout"] for s in review["scripts"]] == ["team/reveal"]
    assert review["scripts"][0]["requires"] == ["alpine"] and "dataset.ready" in review["scripts"][0]["script"]
    assert review["pack"]["additions"] == [{"type": "core/hero", "variations": ["Split photo"]}]

    # Not installed until reviewed.
    assert "acme/team" not in _components(client, site_id)
    r = client.post(f"/api/v1/packs/pending/{review['token']}/install", json={"approve_scripts": False})
    assert r.status_code == 200 and r.json()["scripts"] is False
    components = _components(client, site_id)
    team = components["acme/team"]
    assert team["source"] == "pack" and [v["id"] for v in team["variations"]] == ["grid", "reveal"]
    assert all(v["source"] == "pack:com.example.packs.team" for v in team["variations"])
    hero = [v["id"] for v in components["core/hero"]["variations"]]
    assert hero == ["stacked", "image-right", "image-left", "centered", "cover", "split-photo"]

    api = f"/api/v1/sites/{site_id}"
    home = _home(client, site_id)
    team_section = client.post(f"{api}/pages/{home}/sections", json={"component": "acme/team", "variant": "reveal",
                                                                     "values": {"people": [{"name": "Ana"}]}}).json()  # fmt: skip
    client.post(f"{api}/pages/{home}/sections", json={"component": "core/hero", "variant": "split-photo"})
    html = client.get(f"{api}/preview/{home}").text
    part = html.split(f'id="s-{team_section["id"]}"', 1)[1].split("</section>", 1)[0]
    assert "x-data" not in part and "@click" not in part and "onclick" not in part and "evil()" not in part
    assert "data-ps-script" not in html.split(f'id="s-{team_section["id"]}"', 1)[1][:40] and "_ps/" not in html
    assert (
        "&.ps-v-split-photo {\n& .hero__inner { grid-template-columns: 1fr 1fr;" in html and "ps-v-split-photo" in html
    )


def test_approved_scripts_run_and_updates_replace(client: TestClient, settings: Settings, site_id: str) -> None:
    _install(client, _pack(), approve=True)
    api = f"/api/v1/sites/{site_id}"
    home = _home(client, site_id)
    section = client.post(f"{api}/pages/{home}/sections", json={"component": "acme/team", "variant": "reveal",
                                                                "values": {"people": [{"name": "Ana"}]}}).json()  # fmt: skip
    html = client.get(f"{api}/preview/{home}").text
    assert f'data-ps-section="{section["id"]}" data-ps-script="acme/team#reveal"' in html
    part = html.split(f'id="s-{section["id"]}"', 1)[1].split("</section>", 1)[0]
    assert 'x-data="{ open: false }"' in part and '@click="open = !open"' in part
    assert "onclick" not in part and "evil()" not in part  # never kept, approved or not
    assert "_ps/lib/alpine-3.17.5/cdn.min.js" in html and "_ps/sections/acme--team--reveal.js" in html
    assert "el.dataset.ready = 'yes';" in client.get(f"/site/{site_id}/_ps/sections/acme--team--reveal.js").text

    # A newer version is reviewed against the installed one, then replaces it.
    review = _upload(client, _pack("1.1.0", **{"team/variations/grid/variation.json": '{"name": "Grid of people"}'}))
    assert review["installed"]["version"] == "1.0.0" and review["pack"]["version"] == "1.1.0"
    client.post(f"/api/v1/packs/pending/{review['token']}/install", json={"approve_scripts": False})
    listed = {p["id"]: p for p in client.get("/api/v1/packs").json()}["com.example.packs.team"]
    assert listed["version"] == "1.1.0" and listed["scripts"] is False and listed["used"] == {"Lumen": 1}
    assert _components(client, site_id)["acme/team"]["variations"][0]["name"] == "Grid of people"
    # Kept across restarts.
    from studioapps.pages.app import create_app

    with TestClient(create_app(settings)) as fresh:
        assert "com.example.packs.team" in fresh.app.state.library.packs  # type: ignore[attr-defined]


def test_sites_turn_packs_off_and_packs_can_be_removed(client: TestClient, settings: Settings, site_id: str) -> None:
    _install(client, _pack(), approve=False)
    api = f"/api/v1/sites/{site_id}"
    home = _home(client, site_id)
    client.post(f"{api}/pages/{home}/sections", json={"component": "acme/team", "values": {"heading": "People"}})
    hero = client.post(f"{api}/pages/{home}/sections", json={"component": "core/hero", "variant": "split-photo",
                                                             "values": {"heading": "Kept"}}).json()  # fmt: skip
    assert client.get(f"{api}/packs").json() == [{"id": "com.example.packs.team", "name": "Team pack", "on": True}]
    assert client.put(f"{api}/packs/com.example.packs.team", json={"on": False}).json()["on"] is False
    assert "acme/team" not in _components(client, site_id)
    html = client.get(f"{api}/preview/{home}").text
    assert "Kept" in html and "ps-v-split-photo" not in html  # back to the type's first layout, content kept
    client.put(f"{api}/packs/com.example.packs.team", json={"on": True})
    assert "acme/team" in _components(client, site_id)

    assert client.delete("/api/v1/packs/com.example.packs.team").status_code == 204
    assert client.get("/api/v1/packs").json() == [] and "acme/team" not in _components(client, site_id)
    preview = client.get(f"{api}/preview/{home}").text
    assert "Kept" in preview and hero["id"] and "This section uses acme/team, which isn't installed." in preview
    client.post(f"{api}/publish")
    published = (settings.sites_dir / site_id / "public" / "index.html").read_text()
    assert "Kept" in published and "ps-missing" not in published and "People" not in published
    assert client.delete("/api/v1/packs/com.example.packs.team").status_code == 404


def test_bad_packs_are_refused(client: TestClient) -> None:
    def bad(**files: Any) -> list[str]:
        r = client.post("/api/v1/packs/upload", files={"file": ("p.zip", _pack(**files), "application/zip")})
        assert r.status_code == 422, r.text
        return r.json()["report"]["errors"]  # type: ignore[no-any-return]

    assert "pack.json: version should look like 1.0.0." in bad(
        **{"pack.json": json.dumps({"format": "studiopack/1", "id": "com.x.y", "version": "1"})}
    )
    claim = {"id": "core/team", "version": "1.0.0", "fields": [], "variations": ["grid"]}
    errors = bad(**{"team/type.json": json.dumps(claim)})
    assert any("an id of its own" in e for e in errors), errors
    loud = "& .team { color: navy; }"
    assert any(
        "acme/team: it doesn't follow the brand (line 1: color: a fixed colour (navy))" in e
        for e in bad(**{"team/section.css": loud})
    )
    r = client.post("/api/v1/packs/upload", files={"file": ("p.zip", b"not a zip", "application/zip")})
    assert r.status_code == 422
    assert client.post("/api/v1/packs/pending/0123456789abcdef01234567/install", json={}).status_code == 404


def test_only_owners_install_packs(client: TestClient, settings: Settings, site_id: str) -> None:
    conn = sqlite3.connect(settings.main_database)
    conn.row_factory = sqlite3.Row
    auth.create_user(conn, "ed@example.com", "Ed", "editor password!", "user")
    conn.commit()
    client.cookies.clear()
    r = client.post("/api/v1/auth/login", json={"email": "ed@example.com", "password": "editor password!"})
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    assert client.post("/api/v1/packs/upload", files={"file": ("p.zip", _pack(), "application/zip")}).status_code == 403
    assert client.put(f"/api/v1/sites/{site_id}/packs/x", json={"on": False}).status_code == 403


# --------------------------------------------------------------------------- exporting


def test_exporting_a_layout_and_a_type(client: TestClient, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    r = client.get(f"{api}/library/export", params={"type": "core/hero", "variation": "cover"})
    assert r.status_code == 200 and 'filename="core-hero-cover.zip"' in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        names = set(zf.namelist())
        assert json.loads(zf.read("hero/type.json")) == {"extends": "core/hero"}
        assert (
            json.loads(zf.read("hero/variations/cover-copy/variation.json"))["name"] == "Image behind the text (copy)"
        )
    assert {"pack.json", "hero/variations/cover-copy/section.html", "hero/variations/cover-copy/section.css"} <= names
    # It installs beside the original, ready to change.
    _install(client, r.content, approve=False)
    hero = _components(client, site_id)["core/hero"]
    assert hero["variations"][-1] == hero["variations"][-1] | {
        "id": "cover-copy",
        "name": "Image behind the text (copy)",
    }

    _install(client, _pack(), approve=True)
    r = client.get(f"{api}/library/export", params={"type": "acme/team"})
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        team = json.loads(zf.read("team/type.json"))
        assert team["id"] == "acme/team" and team["variations"] == ["grid", "reveal"]
        assert zf.read("team/variations/reveal/section.js").decode() == "el.dataset.ready = 'yes';"
    assert client.get(f"{api}/library/export", params={"type": "core/nope"}).status_code == 404
    assert client.get(f"{api}/library/export", params={"type": "core/hero", "variation": "nope"}).status_code == 404
