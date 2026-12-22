"""0.8: behind StudioHub."""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from studioapps.pages import hub
from studioapps.pages.app import create_app
from studioapps.pages.config import Settings

KEY = Ed25519PrivateKey.generate()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token(aud: str = "pages", exp: float | None = None, key: Ed25519PrivateKey = KEY, kid: str = "k1") -> str:
    head = _b64(json.dumps({"alg": "EdDSA", "kid": kid}).encode())
    body = _b64(json.dumps({"aud": aud, "exp": int(exp or time.time() + 60), "iss": "hub"}).encode())
    return f"{head}.{body}.{_b64(key.sign(f'{head}.{body}'.encode()))}"


JWKS = {"keys": [{"kty": "OKP", "crv": "Ed25519", "kid": "k1",
                  "x": _b64(KEY.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))}]}  # fmt: skip


@pytest.fixture
def hub_settings(tmp_path: Path, settings: Settings) -> Settings:
    root = tmp_path / "hubdata"
    return Settings(
        data_dir=root / "_apps" / "pages", web_dir=settings.web_dir, hub=True, hub_root=root,
        base_path="/pages", hub_url="http://studiohub-app:8090", app_credential="shc_x",
        gateway_ips=("testclient",), edge_dir=root / "_apps" / "pages" / "edge",
    )  # fmt: skip


@pytest.fixture
def gateway(hub_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(hub, "_get_json", lambda url, credential="": JWKS if url.endswith("jwks.json") else {})
    monkeypatch.setattr(hub, "report_started", lambda settings: None)
    hub._ready.clear()
    with TestClient(create_app(hub_settings)) as c:
        yield c


def person(
    account: str = "acme", user: str = "usr_hub1", role: str = "owner", name: str = "Zoë Owner"
) -> dict[str, str]:
    from urllib.parse import quote

    return {"X-Studio-Account": account, "X-Studio-Account-Id": f"acc_{account.replace('-', '')}1",
            "X-Studio-User": user, "X-Studio-Email": f"{user}@example.com", "X-Studio-Name": quote(name),
            "X-Studio-Role": role, "X-Studio-Csrf": "hubcsrf"}  # fmt: skip


def test_manifest_and_health(gateway: TestClient) -> None:
    m = gateway.get("/_studio/manifest").json()
    assert m["slug"] == "pages" and [r["id"] for r in m["roles"]] == ["owner", "user"] and m["contract"] == 2
    assert gateway.get("/_studio/health").json()["status"] == "ok"


def test_only_the_gateway(hub_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    other = Settings(
        **{**{f: getattr(hub_settings, f) for f in hub_settings.__slots__}, "gateway_ips": ("172.31.250.2",)}
    )  # type: ignore[attr-defined]
    with TestClient(create_app(other)) as c:
        r = c.get("/pages/api/v1/auth/me", headers=person())
        assert r.status_code == 403 and r.json()["title"] == "Open Pages from StudioHub"
        assert c.get("/_studio/manifest").status_code == 200  # the hub's own calls: signed instead


def test_people_come_from_the_gateway(gateway: TestClient, hub_settings: Settings) -> None:
    me = gateway.get("/pages/api/v1/auth/me", headers=person())
    assert me.status_code == 200, me.text
    assert me.json()["user"]["name"] == "Zoë Owner" and me.json()["user"]["role"] == "owner"
    assert me.json()["csrf"] == "hubcsrf"
    assert gateway.get("/pages/api/v1/auth/status", headers=person()).json() == {"needs_setup": False}
    # Each account has its own folder, with a sample site to start from.
    assert (hub_settings.hub_root / "acme" / "pages" / "pages.db").is_file()  # type: ignore[operator]
    sites = gateway.get("/pages/api/v1/sites", headers=person()).json()
    assert len(sites) == 1
    other = gateway.get("/pages/api/v1/sites", headers=person("bakery", "usr_hub2")).json()
    assert other[0]["id"] != sites[0]["id"]

    # Changes need the hub's security token; signing in and out is the hub's.
    site = sites[0]["id"]
    body = {"value": {"url": "https://acme.example"}}
    assert gateway.put(f"/pages/api/v1/sites/{site}/publishing", json=body, headers=person()).status_code == 403
    ok = gateway.put(
        f"/pages/api/v1/sites/{site}/publishing", json=body, headers=person() | {"X-CSRF-Token": "hubcsrf"}
    )
    assert ok.status_code == 200
    assert gateway.post("/pages/api/v1/auth/login", json={}, headers=person()).status_code == 409

    # Roles are the hub's: a user sees only the sites they're given, and can't do an owner's things.
    user = person(user="usr_hub3", role="user") | {"X-CSRF-Token": "hubcsrf"}
    assert gateway.get("/pages/api/v1/sites", headers=user).json() == []
    assert gateway.put(f"/pages/api/v1/sites/{site}/publishing", json=body, headers=user).status_code == 404
    owner = person() | {"X-CSRF-Token": "hubcsrf"}
    them = next(
        p for p in gateway.get("/pages/api/v1/people", headers=owner).json() if p["email"].startswith("usr_hub3")
    )
    assert them["fromHub"] and them["role"] == "user"
    r = gateway.put(f"/pages/api/v1/sites/{site}/members/{them['id']}", json={"role": "editor"}, headers=owner)
    assert r.status_code == 200, r.text
    assert [s["role"] for s in gateway.get("/pages/api/v1/sites", headers=user).json()] == ["editor"]
    assert gateway.put(f"/pages/api/v1/sites/{site}/publishing", json=body, headers=user).status_code == 403
    # People and their roles are the hub's to change.
    new = {"email": "x@example.com", "password": "a long password!"}
    assert gateway.post("/pages/api/v1/people", json=new, headers=owner).status_code == 409
    # No account named: nothing.
    assert gateway.get("/pages/api/v1/sites", headers={"X-Studio-User": "x"}).status_code == 404
    assert gateway.get("/pages/api/v1/sites", headers=person("../etc")).status_code == 404


def test_the_page_carries_the_base_path(gateway: TestClient) -> None:
    page = gateway.get("/pages/pages", headers=person())
    assert page.status_code == 200
    assert 'window.__STUDIO__ = {"base": "/pages", "hub": true}' in page.text
    assert '<script src="/_hub/bar.js" defer></script>' in page.text
    site = gateway.get("/pages/api/v1/sites", headers=person()).json()[0]["id"]
    info = gateway.get(f"/pages/api/v1/sites/{site}", headers=person()).json()
    assert info["preview_base"] == f"/pages/site/{site}"
    preview = gateway.get(f"/pages/site/{site}/", headers=person())
    assert preview.status_code == 200 and f'href="/pages/site/{site}/features"' in preview.text


def _signed() -> dict[str, str]:
    return {"Authorization": f"Bearer {token()}"}


def test_signed_calls(gateway: TestClient, hub_settings: Settings) -> None:
    base = "/_studio/accounts/acme"
    assert gateway.post(f"{base}/provision", json={"account_id": "acc_acme1"}).status_code == 401
    for bad in (token(aud="mail"), token(exp=time.time() - 60), token(key=Ed25519PrivateKey.generate()), "x.y.z"):
        r = gateway.post(
            f"{base}/provision", json={"account_id": "acc_acme1"}, headers={"Authorization": f"Bearer {bad}"}
        )
        assert r.status_code == 401, bad
    r = gateway.post(f"{base}/provision", json={"account_id": "acc_acme1"}, headers=_signed())
    assert r.json() == {"account": "acme", "provisioned": True}

    doc = {"id": "usr_hub9", "userName": "nina@example.com", "name": {"formatted": "Nina"}, "role": "owner"}
    assert gateway.put(f"{base}/users/usr_hub9", json=doc, headers=_signed()).status_code == 200
    assert gateway.delete(f"{base}/users/usr_hub9", headers=_signed()).status_code == 204
    import sqlite3

    conn = sqlite3.connect(hub_settings.hub_root / "acme" / "pages" / "pages.db")  # type: ignore[operator]
    assert conn.execute(
        "SELECT name, role, active, password_hash FROM users WHERE hub_user_id = 'usr_hub9'"
    ).fetchone() == (
        "Nina",
        "owner",
        0,
        "!",
    )
    assert gateway.get(f"{base}/local-users", headers=_signed()).json() == {"data": []}
    assert gateway.post(f"{base}/sessions/revoke", headers=_signed()).status_code == 204


def test_local_users_move_to_the_hub(gateway: TestClient, hub_settings: Settings) -> None:
    from studioapps.pages.auth import create_user
    from studioapps.pages.db import connect, transaction

    own = hub.ensure_account(hub_settings, "acme", gateway.app.state.library)  # type: ignore[attr-defined]
    conn = connect(own.main_database)
    with transaction(conn):
        local = create_user(conn, "olive@example.com", "Olive", "correct horse battery", "owner")
    conn.close()
    listed = gateway.get("/_studio/accounts/acme/local-users", headers=_signed()).json()["data"]
    assert listed == [{"id": local, "email": "olive@example.com", "name": "Olive", "role": "owner"}]
    assert "password" not in json.dumps(listed)
    assert gateway.delete(f"/_studio/accounts/acme/local-users/{local}", headers=_signed()).status_code == 204
    assert gateway.get("/_studio/accounts/acme/local-users", headers=_signed()).json() == {"data": []}
    # Arriving through the hub with the same email links to the same person.
    me = gateway.get(
        "/pages/api/v1/auth/me", headers=person(user="usr_olive") | {"X-Studio-Email": "olive@example.com"}
    )
    assert me.json()["user"]["id"] == local


def test_valid_usernames() -> None:
    assert hub.valid_username("acme") and hub.valid_username("a1-b2")
    for bad in ("", "Acme", "-acme", "a--b", "../x", "a_b", "x" * 64):
        assert not hub.valid_username(bad)


def test_cli_needs_an_account(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: Any) -> None:
    from studioapps.pages import cli

    monkeypatch.setenv("PAGES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_HUB", "on")
    with pytest.raises(SystemExit, match="--account"):
        cli.main(["sites"])


def _asking(user: str, role: str) -> dict[str, str]:
    head = _b64(json.dumps({"alg": "EdDSA", "kid": "k1"}).encode())
    claims = {
        "aud": "pages",
        "exp": int(time.time() + 60),
        "iss": "hub",
        "sub": "studiohub",
        "user": user,
        "role": role,
    }
    body = _b64(json.dumps(claims).encode())
    return {"Authorization": f"Bearer {head}.{body}.{_b64(KEY.sign(f'{head}.{body}'.encode()))}"}


def test_home_figures_messages_and_activity(
    gateway: TestClient, hub_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Contract 2 (StudioHub's Home): the account's sites added up, unread messages for those who
    may read them, and publishing and messages told to the hub."""
    import sqlite3

    from studioapps.pages import hooks

    manifest = gateway.get("/_studio/manifest").json()
    assert manifest["contract"] == 2 and manifest["attention"] is True
    assert [s["id"] for s in manifest["stats"]][:3] == ["visits_week", "messages_week", "unread_messages"]
    assert {e["type"]: e.get("roles") for e in manifest["events"]} == {
        "site.published": None,
        "message.received": ["owner"],
    }
    assert [a["id"] for a in manifest["actions"]] == ["people.list"]  # sales come from Ledger's invoice.paid
    example = next(e for e in manifest["events"] if e["type"] == "message.received")["example"]
    assert {"email", "message", "name", "page", "site"} <= set(example)
    base = "/_studio/accounts/acme"
    gateway.post(f"{base}/provision", json={"account_id": "acc_acme1"}, headers=_signed())
    doc = {"id": "usr_ed", "userName": "ed@example.com", "name": {"formatted": "Ed"}, "role": "user"}
    assert gateway.put(f"{base}/users/usr_ed", json=doc, headers=_signed()).status_code == 200
    own = hub_settings.for_account("acme")
    main = sqlite3.connect(own.main_database)
    site = main.execute("SELECT id FROM sites").fetchone()[0]
    ed = main.execute("SELECT id FROM users WHERE hub_user_id = 'usr_ed'").fetchone()[0]
    main.close()
    conn = sqlite3.connect(own.sites_dir / site / "site.db")
    for n in range(3):
        conn.execute(
            "INSERT INTO messages (id, section_id, page_path, fields, received_at, read) VALUES (?, 's', '/', '{}', ?, ?)",
            (f"msg_{n}", "2099-01-01T00:00:00.000Z", 1 if n == 2 else 0),
        )
    conn.commit()
    conn.close()

    figures = gateway.get(f"{base}/stats", headers=_signed()).json()["stats"]
    assert figures["sites"] == 1 and figures["unread_messages"] == 2 and figures["messages_week"] == 3
    assert figures["visits_week"] == 0
    owner = gateway.get(f"{base}/attention?user=usr_owner", headers=_asking("usr_owner", "owner")).json()["items"]
    assert owner == [
        {
            "key": f"unread-{site}",
            "text": "2 unread messages",
            "count": 2,
            "level": "normal",
            "link": f"/pages/messages?site={site}",
        }
    ]
    assert gateway.get(f"{base}/attention?user=usr_ed", headers=_asking("usr_ed", "user")).json() == {"items": []}
    main = sqlite3.connect(own.main_database)
    main.execute(
        "INSERT OR REPLACE INTO site_members (site_id, user_id, role, added_at) VALUES (?, ?, 'editor', 'x')",
        (site, ed),
    )
    main.commit()
    main.close()
    assert len(gateway.get(f"{base}/attention", headers=_asking("usr_ed", "user")).json()["items"]) == 1
    assert gateway.get(f"{base}/attention?user=usr_x", headers=_asking("usr_ed", "user")).status_code == 400

    sent: list[tuple[str, dict[str, Any]]] = []

    class Reply:
        def __enter__(self) -> Reply:
            return self

        def __exit__(self, *_: Any) -> None:
            return None

        def read(self) -> bytes:
            return b""

    def urlopen(request: Any, timeout: float = 0) -> Reply:
        sent.append((request.full_url, json.loads(request.data)))
        return Reply()

    monkeypatch.setattr(hooks.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(hooks._pool, "submit", lambda fn: fn())
    conn = sqlite3.connect(own.sites_dir / site / "site.db")
    conn.row_factory = sqlite3.Row
    try:
        assert hooks.tell_hub(conn, "message.received", "message-msg_0", {"from": "Sam"}, link=f"/messages?site={site}")
    finally:
        conn.close()
    url, event = sent[0]
    assert url == "http://studiohub-app:8090/_hub/api/apps/pages/events"
    assert event["account"] == "acme" and event["type"] == "message.received" and event["id"] == "message-msg_0"
    assert event["data"]["site"]["id"] == site and event["data"]["from"] == "Sam"
    assert event["link"] == f"/pages/messages?site={site}"


def test_search_for_the_hubs_search_everywhere(gateway: TestClient, hub_settings: Settings) -> None:
    """Contract 2 search (StudioHub design §7.4): pages and posts on the sites the person works on;
    authors find posts but not pages, as in Pages itself."""
    import sqlite3

    base = "/_studio/accounts/acme"
    gateway.post(f"{base}/provision", json={"account_id": "acc_acme1"}, headers=_signed())
    doc = {"id": "usr_al", "userName": "al@example.com", "name": {"formatted": "Al"}, "role": "user"}
    assert gateway.put(f"{base}/users/usr_al", json=doc, headers=_signed()).status_code == 200
    own = hub_settings.for_account("acme")
    main = sqlite3.connect(own.main_database)
    site = main.execute("SELECT id FROM sites").fetchone()[0]
    al = main.execute("SELECT id FROM users WHERE hub_user_id = 'usr_al'").fetchone()[0]
    main.close()
    conn = sqlite3.connect(own.sites_dir / site / "site.db")
    page = conn.execute("SELECT id, title FROM pages WHERE is_item_template = 0 ORDER BY title LIMIT 1").fetchone()
    collection = conn.execute("SELECT id FROM collections LIMIT 1").fetchone()
    if collection is None:
        conn.execute("INSERT INTO collections (id, name, definition) VALUES ('col_t', 'Journal', '{}')")
        collection = ("col_t",)
    conn.execute(
        'INSERT INTO items (id, collection_id, slug, "values", status, published_at) VALUES (?, ?, ?, ?, ?, ?)',
        ("itm_t", collection[0], "winter-solstice", '{"title": "Winter solstice notes"}', "published", "2026-12-01"),
    )
    conn.commit()
    conn.close()

    path = f"{base}/search?q="
    found = gateway.get(path + page[1].split()[0], headers=_asking("usr_owner", "owner")).json()["results"]
    hit = next(r for r in found if r["type"] == "page")
    assert hit["title"] == page[1] and hit["link"] == f"/pages/pages/{site}/{page[0]}"
    posts = gateway.get(path + "solstice", headers=_asking("usr_owner", "owner")).json()["results"]
    assert posts == [
        {
            "type": "post",
            "title": "Winter solstice notes",
            "subtitle": posts[0]["subtitle"],
            "link": f"/pages/collections/{collection[0]}/itm_t?site={site}",
        }
    ]
    assert posts[0]["subtitle"].endswith("2026-12-01")

    # Not on the site: nothing. An author: posts, not pages.
    assert gateway.get(path + "solstice", headers=_asking("usr_al", "user")).json() == {"results": []}
    main = sqlite3.connect(own.main_database)
    main.execute("INSERT INTO site_members (site_id, user_id, role, added_at) VALUES (?, ?, 'author', 'x')", (site, al))
    main.commit()
    main.close()
    assert len(gateway.get(path + "solstice", headers=_asking("usr_al", "user")).json()["results"]) == 1
    author = gateway.get(path + page[1].split()[0], headers=_asking("usr_al", "user")).json()["results"]
    assert not any(r["type"] == "page" for r in author)
    assert gateway.get(path + "x&user=usr_y", headers=_asking("usr_al", "user")).status_code == 400
    assert gateway.get("/_studio/manifest").json()["search"] is True


def test_emails_go_through_the_hub(gateway: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """StudioHub design §5.3: behind the hub, a site's message emails are handed to the hub, which
    sends them with the account's sending setup. Only "Send messages to" is needed here."""
    import io
    import json as jsonlib

    from studioapps.pages import mail

    handed: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    def hub_open(request: Any, timeout: float) -> Any:
        handed.append((request.full_url, jsonlib.loads(request.data), dict(request.header_items())))
        return io.BytesIO(b'{"id": "mail_1", "status": "waiting"}')

    monkeypatch.setattr(mail, "HUB_OPEN", hub_open)
    site = gateway.get("/pages/api/v1/sites", headers=person()).json()[0]["id"]
    api = f"/pages/api/v1/sites/{site}/mail"
    writer = person() | {"X-CSRF-Token": "hubcsrf"}
    shown = gateway.get(api, headers=person()).json()
    assert shown["throughHub"] is True and shown["configured"] is False
    saved = gateway.put(api, json={"value": {"to": "zoe@example.com"}}, headers=writer)
    assert saved.status_code == 200, saved.text
    assert saved.json()["configured"] is True and saved.json()["host"] == ""

    sent = gateway.post(f"{api}/test", headers=writer).json()
    assert sent == {"sent": True, "to": "zoe@example.com"}
    [(url, body, headers)] = handed
    assert url == "http://studiohub-app:8090/_hub/api/apps/pages/accounts/acme/mail"
    assert headers["Authorization"] == "Bearer shc_x"
    assert body["to"] == "zoe@example.com" and body["subject"].endswith("A test from Pages")

    def hub_down(request: Any, timeout: float) -> Any:
        raise OSError("connection refused")

    monkeypatch.setattr(mail, "HUB_OPEN", hub_down)
    failed = gateway.post(f"{api}/test", headers=writer).json()
    assert failed["sent"] is False and "Couldn't reach StudioHub" in failed["error"]


def _pack_zip(pack_id: str, type_id: str) -> bytes:
    import io
    import json as _json
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "pack.json", _json.dumps({"format": "studiopack/1", "id": pack_id, "name": "Test pack", "version": "1.0.0"})
        )
        z.writestr("t/type.json", _json.dumps({"id": type_id, "version": "1.0.0", "name": "Test section", "category": "Headers",
                                              "fields": [{"key": "heading", "type": "text", "label": "Heading"}],
                                              "variations": ["standard"]}))  # fmt: skip
        z.writestr("t/section.html", '<section class="t"><h2>{{heading}}</h2></section>')
        z.writestr("t/variations/standard/variation.json", '{"name": "Standard"}')
    return buf.getvalue()


def test_packs_belong_to_their_account_and_survive_a_restart(
    hub_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pack installed in one account is in that account's palette, not another's, and is still
    there after Pages restarts (each account's packs are in its own folder)."""
    monkeypatch.setattr(hub, "_get_json", lambda url, credential="": JWKS if url.endswith("jwks.json") else {})
    monkeypatch.setattr(hub, "report_started", lambda settings: None)
    acme = person() | {"X-CSRF-Token": "hubcsrf"}
    bakery = person("bakery", "usr_hub2") | {"X-CSRF-Token": "hubcsrf"}

    def palette(c: TestClient, who: dict[str, str]) -> set[str]:
        site = c.get("/pages/api/v1/sites", headers=who).json()[0]["id"]
        return {x["id"] for x in c.get(f"/pages/api/v1/sites/{site}/components", headers=who).json()}

    hub._ready.clear()
    with TestClient(create_app(hub_settings)) as c:
        review = c.post("/pages/api/v1/packs/upload", headers=acme,
                        files={"file": ("p.zip", _pack_zip("com.example.packs.t", "acme/test"), "application/zip")}).json()  # fmt: skip
        assert c.post(f"/pages/api/v1/packs/pending/{review['token']}/install", headers=acme,
                      json={"approve_scripts": False}).status_code == 200  # fmt: skip
        assert "acme/test" in palette(c, acme)
        assert "acme/test" not in palette(c, bakery)
        assert [p["id"] for p in c.get("/pages/api/v1/packs", headers=bakery).json()] == []

    hub._ready.clear()
    with TestClient(create_app(hub_settings)) as c:  # Pages restarted
        assert "acme/test" in palette(c, acme)
        assert [p["id"] for p in c.get("/pages/api/v1/packs", headers=acme).json()] == ["com.example.packs.t"]
        assert "acme/test" not in palette(c, bakery)


def test_standalone_only_parts_answer_409(gateway: TestClient) -> None:
    """What Pages does on its own (0.38) is the hub's here: signing in, the business, looks."""
    who = person()
    for path in ("auth/look", "me/security", "me/look", "install/business", "install/emails", "install/activity"):
        assert gateway.get(f"/pages/api/v1/{path}", headers=who).status_code == 409, path
    for path in ("auth/login/start", "auth/forgot", "auth/link/password"):
        body = {"email": "x@example.com", "purpose": "invite", "token": "x" * 20, "password": "x" * 12}
        assert gateway.post(f"/pages/api/v1/{path}", json=body, headers=who).status_code == 409, path
    assert "look.js" not in gateway.get("/pages/", headers=who).text
