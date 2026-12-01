"""0.7: Forms and Campaign on a site."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import integrations
from studioapps.pages.config import Settings
from studioapps.pages.render.page import studio_ref

FORMS = "https://forms.example.com"
MAIL = "https://mail.example.com/mail"


class FakeApps:
    """Forms and Campaign as they answer today (Forms 1.0, Campaign 0.8)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.down = False

    def __call__(self, url: str, key: str) -> tuple[int, Any]:
        self.calls.append((url, key))
        if self.down:
            raise integrations.AppError("Couldn't reach it: connection refused")
        if key != "good-key":
            return 401, {"title": "Unauthorised"}
        if url == f"{FORMS}/api/v1/me":
            return 200, {"id": "key_1", "name": "Pages", "scopes": ["read"]}
        if url == f"{MAIL}/api/v1/me":
            return 200, {"id": "key_2", "name": "Website", "scopes": ["read"], "account_id": "acc_7"}
        if url.startswith(f"{FORMS}/api/v1/forms"):
            return 200, {
                "data": [
                    {"id": "frm_1", "name": "Contact", "slug": "contact", "status": "open"},
                    {"id": "frm_2", "name": "Old", "slug": "old", "status": "closed"},
                    {"id": "frm_3", "name": "Bad", "slug": "../../x", "status": "open"},
                ],
                "next_cursor": None,
            }
        if url.startswith(f"{MAIL}/api/v1/lists"):
            return 200, {
                "data": [
                    {"id": "lst_1", "name": "Newsletter", "double_opt_in": True, "signup": {"enabled": True}},
                    {"id": "lst_2", "name": "Staff", "double_opt_in": False, "signup": {"enabled": False}},
                ],
                "next_cursor": None,
            }
        return 404, None


@pytest.fixture
def apps(monkeypatch: pytest.MonkeyPatch) -> FakeApps:
    fake = FakeApps()
    monkeypatch.setattr(integrations, "fetch", fake)
    return fake


def _connect(client: TestClient, site_id: str, app: str, url: str, key: str | None = "good-key") -> Any:
    r = client.put(f"/api/v1/sites/{site_id}/integrations/{app}", json={"url": url, "key": key})
    assert r.status_code == 200, r.text
    return r.json()


def test_connecting_keeps_the_key_on_the_server(
    client: TestClient, site_id: str, settings: Settings, apps: FakeApps
) -> None:
    base = f"/api/v1/sites/{site_id}/integrations"
    start = client.get(base).json()
    assert start["forms"]["connected"] is False and start["campaign"]["url"] == ""

    saved = _connect(client, site_id, "forms", FORMS + "/")
    assert saved == {
        "name": "Forms", "url": FORMS, "hasKey": True, "connected": True,
        "check": {"ok": True, "message": "Connected to Forms as “Pages”.",
                  "checkedAt": saved["check"]["checkedAt"]},
    }  # fmt: skip
    assert "good-key" not in client.get(base).text
    assert apps.calls[-1] == (f"{FORMS}/api/v1/me", "good-key")

    # Changing only the address keeps the key; a wrong key is reported, not hidden.
    again = _connect(client, site_id, "forms", FORMS, key=None)
    assert again["hasKey"] and apps.calls[-1][1] == "good-key"
    wrong = _connect(client, site_id, "forms", FORMS, key="nope")
    assert wrong["check"] == {**wrong["check"], "ok": False, "message": "Forms didn't accept the API key."}

    apps.down = True
    down = client.post(f"{base}/forms/check").json()
    assert down["check"]["message"].startswith("Couldn't reach it")

    # Disconnecting removes the key.
    gone = _connect(client, site_id, "forms", "")
    assert gone["connected"] is False and gone["hasKey"] is False

    # Exported templates never carry connections.
    _connect(client, site_id, "campaign", MAIL)
    apps.down = False
    r = client.post(f"/api/v1/sites/{site_id}/export", json={"name": "Mine", "id": "org.example.mine"})
    assert r.status_code == 200 and b"good-key" not in r.content and b"mail.example.com" not in r.content


@pytest.mark.parametrize(
    "url",
    ["ftp://forms.example.com", "http://forms.example.com", "https://forms.example.com/?a=1", "javascript:x"],
)
def test_addresses_are_checked(client: TestClient, site_id: str, apps: FakeApps, url: str) -> None:
    r = client.put(f"/api/v1/sites/{site_id}/integrations/forms", json={"url": url, "key": "k"})
    assert r.status_code == 409


def test_local_apps_for_development(client: TestClient, site_id: str, apps: FakeApps) -> None:
    r = client.put(f"/api/v1/sites/{site_id}/integrations/forms", json={"url": "http://localhost:8099", "key": "k"})
    assert r.status_code == 200


def test_needs_sign_in(anon: TestClient) -> None:
    assert anon.get("/api/v1/sites/x/integrations").status_code == 401
    assert anon.put("/api/v1/sites/x/integrations/forms", json={"url": FORMS}).status_code in (401, 403)


def test_listing_forms_and_lists(client: TestClient, site_id: str, apps: FakeApps) -> None:
    base = f"/api/v1/sites/{site_id}/integrations"
    r = client.get(f"{base}/forms/forms")
    assert r.status_code == 409 and "Settings → Studio Apps" in r.json()["detail"]
    _connect(client, site_id, "forms", FORMS)
    _connect(client, site_id, "campaign", MAIL)
    assert client.get(f"{base}/forms/forms").json() == [{"id": "frm_1", "slug": "contact", "title": "Contact"}]
    assert apps.calls[-1][0] == f"{FORMS}/api/v1/forms?status=open&limit=100"
    assert client.get(f"{base}/campaign/lists").json() == [
        {"id": "lst_1", "name": "Newsletter", "doubleOptIn": True, "signupOpen": True},
        {"id": "lst_2", "name": "Staff", "doubleOptIn": False, "signupOpen": False},
    ]
    apps.down = True
    r = client.get(f"{base}/campaign/lists")
    assert r.status_code == 502 and r.json()["detail"].startswith("Couldn't reach it")


def test_palette_waits_for_the_app(client: TestClient, site_id: str, apps: FakeApps) -> None:
    def palette() -> dict[str, Any]:
        return {c["id"]: c for c in client.get(f"/api/v1/sites/{site_id}/components").json()}

    before = palette()
    assert before["studio/form"]["available"] is False and before["studio/form"]["needs"] == ["forms"]
    assert before["core/text"]["available"] is True
    _connect(client, site_id, "forms", FORMS)
    after = palette()
    assert after["studio/form"]["available"] is True and after["studio/signup"]["available"] is False


def test_studio_ref_addresses() -> None:
    apps = {"forms": {"url": "https://f.example/forms", "account": ""},
            "campaign": {"url": "https://m.example", "account": "acc_7"}}  # fmt: skip
    assert studio_ref("forms", {"slug": "contact", "title": "Contact"}, apps) == {
        "url": "https://f.example/forms/f/contact?embed=1",
        "page": "https://f.example/forms/f/contact",
        "origin": "https://f.example",
        "title": "Contact",
    }
    assert studio_ref("forms", {"slug": "a/../b"}, apps) == ""
    assert studio_ref("campaign", {"id": "lst_1"}, apps) == {
        "action": "https://m.example/a/acc_7/f/lst_1",
        "name": "",
    }
    assert studio_ref("campaign", {"id": "lst_1"}, {}) == ""
    single = {"campaign": {"url": "https://m.example", "account": ""}}
    assert studio_ref("campaign", {"id": "lst_1"}, single)["action"] == "https://m.example/f/lst_1"  # type: ignore[index]


def _add(client: TestClient, site_id: str, component: str, values: dict[str, Any]) -> str:
    r = client.post(f"/api/v1/sites/{site_id}/pages/about/sections", json={"component": component, "position": 2})
    assert r.status_code in (200, 201), r.text
    sid = r.json()["id"]
    r = client.patch(f"/api/v1/sites/{site_id}/sections/{sid}", json={"values": values})
    assert r.status_code == 200, r.text
    return str(sid)


def test_form_and_signup_on_the_published_site(
    client: TestClient, site_id: str, settings: Settings, apps: FakeApps
) -> None:
    _connect(client, site_id, "forms", FORMS)
    _connect(client, site_id, "campaign", MAIL)
    _add(client, site_id, "studio/form", {"form": {"id": "frm_1", "slug": "contact", "title": "Contact us"}})
    _add(client, site_id, "studio/signup", {"list": {"id": "lst_1", "name": "Newsletter"}, "askName": True})

    r = client.post(f"/api/v1/sites/{site_id}/publish")
    assert r.status_code == 200, r.text
    page = (settings.sites_dir / site_id / "public" / "about" / "index.html").read_text()
    assert (
        '<iframe class="form__frame" src="https://forms.example.com/f/contact?embed=1" title="Contact us" '
        'data-ps-frame="https://forms.example.com" style="height: 640px"></iframe>'
    ) in page
    assert 'href="https://forms.example.com/f/contact">Open the form on its own page' in page
    assert "addEventListener('message'" in page and "e.origin!==f.dataset.psFrame" in page
    assert 'action="https://mail.example.com/mail/a/acc_7/f/lst_1"' in page
    assert 'name="first_name"' in page and 'name="website" tabindex="-1"' in page
    assert "good-key" not in page

    # The preview may show Forms' frame, and nothing else.
    about = client.get(f"/api/v1/sites/{site_id}/pages/about").json()
    preview = client.get(f"/api/v1/sites/{site_id}/preview/{about['id']}")
    csp = preview.headers["Content-Security-Policy"]
    assert csp.endswith("; frame-src https://forms.example.com") and "script-src 'self';" in csp

    # Disconnected: the published sections show nothing; the editor's preview says what's missing.
    _connect(client, site_id, "forms", "")
    client.post(f"/api/v1/sites/{site_id}/publish")
    page = (settings.sites_dir / site_id / "public" / "about" / "index.html").read_text()
    assert "<iframe" not in page and "Choose a Forms form" not in page and "addEventListener('message'" not in page
    preview = client.get(f"/api/v1/sites/{site_id}/preview/{about['id']}")
    assert "Choose a Forms form for this section." in preview.text
    assert "frame-src" not in preview.headers["Content-Security-Policy"]


def test_picked_values_are_cleaned(client: TestClient, site_id: str, apps: FakeApps) -> None:
    _connect(client, site_id, "forms", FORMS)
    sid = _add(client, site_id, "studio/form", {"form": {"slug": "contact", "title": '"><script>x</script>'}})
    about = client.get(f"/api/v1/sites/{site_id}/pages/about").json()
    html = client.get(f"/api/v1/sites/{site_id}/preview/{about['id']}").text
    assert "<script>x" not in html and 'title="&quot;&gt;&lt;script&gt;x&lt;/script&gt;"' in html
    client.patch(f"/api/v1/sites/{site_id}/sections/{sid}", json={"values": {"form": {"slug": 'x" onload="y'}}})
    html = client.get(f"/api/v1/sites/{site_id}/preview/{about['id']}").text
    assert "onload" not in html and "Choose a Forms form" in html
    stored = json.dumps(client.get(f"/api/v1/sites/{site_id}/pages/about").json())
    assert "studio/form" in stored


def test_connections_move_to_the_apps_new_names(settings: Settings) -> None:
    """0.20: MailStudio is Campaign and FormStudio is Forms; saved connections follow."""
    from importlib import resources

    from studioapps.pages.db import connect

    sql = resources.files("studioapps.pages.migrations").joinpath("009_studio_app_names.sql").read_text()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    conn = connect(settings.data_dir / "old.db")
    conn.execute("CREATE TABLE site (settings TEXT)")
    old = {"integrations": {"mailstudio": {"url": MAIL, "key": "k", "account": "acc_7"}, "formstudio": {"url": FORMS}}}
    conn.execute("INSERT INTO site VALUES (?)", (json.dumps(old | {"lang": "en"}),))
    conn.executescript(sql)
    moved = json.loads(conn.execute("SELECT settings FROM site").fetchone()[0])
    assert moved == {
        "lang": "en",
        "integrations": {"campaign": old["integrations"]["mailstudio"], "forms": old["integrations"]["formstudio"]},
    }
    conn.executescript(sql)  # and again changes nothing
    assert json.loads(conn.execute("SELECT settings FROM site").fetchone()[0]) == moved
