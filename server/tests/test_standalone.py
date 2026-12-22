"""Pages on its own, without StudioHub (0.38): invitations, forgotten passwords, two-step sign-in,
the business's look, email designs, each person's look, and the Owner area."""

import io
import re
import sqlite3
import time
from email.message import EmailMessage
from typing import Any

import pytest
from conftest import OWNER, login, sign_in_as
from fastapi.testclient import TestClient
from PIL import Image
from studioapps.auth import totp
from test_forms import FakeSMTP, _contact_form, _send, smtp  # noqa: F401 (fixture)

from studioapps.pages import cli, email_design
from studioapps.pages.api import auth as auth_api
from studioapps.pages.config import Settings

SENDING = {"host": "smtp.example.com", "username": "site", "password": "right", "sender": "pages@acme.example"}
NEW = "a brand new long password"


def _png(colour: str = "teal") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 20), colour).save(out, "PNG")
    return out.getvalue()


def _set_up_sending(client: TestClient) -> None:
    r = client.put("/api/v1/install/sending", json=SENDING)
    assert r.status_code == 200, r.text


def _part(message: EmailMessage, kind: str) -> str:
    part = message.get_body((kind,))
    assert part is not None
    return str(part.get_content())


def _token(message: EmailMessage, page: str) -> str:
    found = re.search(rf"/{page}#([A-Za-z0-9_-]+)", _part(message, "plain"))
    assert found, _part(message, "plain")
    return found.group(1)


def _use(client: TestClient, purpose: str, token: str, password: str = NEW) -> Any:
    return client.post("/api/v1/auth/link/password", json={"purpose": purpose, "token": token, "password": password})


# --------------------------------------------------------------------------- signing in


def test_the_password_needs_the_first_step(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    body = {"email": OWNER["email"], "password": OWNER["password"]}
    assert client.post("/api/v1/auth/login", json=body).status_code == 422
    # A token for someone else, or made up, is refused.
    other = client.post("/api/v1/auth/login/start", json={"email": "someone@example.com"}).json()["token"]
    assert client.post("/api/v1/auth/login", json=body | {"token": other}).status_code == 422
    assert client.post("/api/v1/auth/login", json=body | {"token": "1.0~made-up-é"}).status_code == 422
    # Faster than a person could type it: refused.
    monkeypatch.setattr(auth_api, "STEP_MIN_SECONDS", 1.0)
    assert login(client, OWNER["email"], OWNER["password"]).status_code == 422


def test_keep_me_signed_in(client: TestClient) -> None:
    kept = login(client, OWNER["email"], OWNER["password"]).headers["set-cookie"]
    brief = login(client, OWNER["email"], OWNER["password"], remember=False).headers["set-cookie"]
    assert "Max-Age=2592000" in kept and "Max-Age" not in brief and "expires" not in brief.lower()
    assert client.get("/api/v1/auth/me").status_code == 200


def test_change_password_signs_out_elsewhere(client: TestClient) -> None:
    elsewhere = TestClient(client.app)
    assert login(elsewhere, OWNER["email"], OWNER["password"]).status_code == 200
    bad = client.post("/api/v1/auth/password", json={"current": "not it at all", "new": NEW})
    assert bad.status_code == 422
    assert client.post("/api/v1/auth/password", json={"current": OWNER["password"], "new": NEW}).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 200
    assert elsewhere.get("/api/v1/auth/me").status_code == 401


# --------------------------------------------------------------------------- invitations


def test_invitation(client: TestClient, site_id: str, smtp: type[FakeSMTP]) -> None:  # noqa: F811
    _set_up_sending(client)
    client.put("/api/v1/install/business", json={"name": "Acme Bakery"})
    made = client.post(
        "/api/v1/people",
        json={"email": "ruby@example.net", "name": "Ruby", "site": site_id, "site_role": "author"},
    )
    assert made.status_code == 201, made.text
    person = made.json()
    assert person["invited"] and person["invite_sent"] and person["sites"][0]["role"] == "author"
    [sent] = smtp.sent
    assert sent["To"] == "ruby@example.net" and "Acme Bakery" in sent["From"]
    token = _token(sent, "welcome")
    assert person["invite_url"].endswith(token) and "Choose my password" in _part(sent, "html")

    ruby = TestClient(client.app)
    assert login(ruby, "ruby@example.net", "!invited").status_code == 401
    seen = ruby.post("/api/v1/auth/link", json={"purpose": "invite", "token": token}).json()
    assert seen["email"] == "ruby@example.net" and seen["website"]
    assert ruby.post("/api/v1/auth/link", json={"purpose": "reset", "token": token}).status_code == 422
    assert _use(ruby, "invite", token, "short").status_code == 422
    done = _use(ruby, "invite", token)
    assert done.status_code == 200 and done.json()["user"]["name"] == "Ruby"
    assert [s["role"] for s in ruby.get("/api/v1/sites").json()] == ["author"]
    assert _use(ruby, "invite", token).status_code == 422  # once only
    assert client.post(f"/api/v1/people/{person['id']}/invite").status_code == 409
    said = [e["text"] for e in client.get("/api/v1/install/activity").json()["data"]]
    assert "Ruby accepted their invitation" in said and "Olive Owner invited Ruby" in said


def test_invitation_without_sending(client: TestClient) -> None:
    """With no way to send, the owner gets the link to pass on; a new one replaces it."""
    made = client.post("/api/v1/people", json={"email": "hannah@example.net"}).json()
    assert made["invite_sent"] is False and "/welcome#" in made["invite_url"]
    again = client.post(f"/api/v1/people/{made['id']}/invite").json()
    old, new = (u.partition("#")[2] for u in (made["invite_url"], again["invite_url"]))
    anon = TestClient(client.app)
    assert _use(anon, "invite", old).status_code == 422 and _use(anon, "invite", new).status_code == 200


def test_someone_invited_isnt_the_last_owner(client: TestClient) -> None:
    me = client.get("/api/v1/auth/me").json()["user"]["id"]
    made = client.post("/api/v1/people", json={"email": "ana@example.net", "role": "owner"}).json()
    assert client.patch(f"/api/v1/people/{me}", json={"role": "user"}).status_code == 409
    assert client.delete(f"/api/v1/people/{made['id']}").status_code == 204


def test_forgotten_password(client: TestClient, smtp: type[FakeSMTP]) -> None:  # noqa: F811
    _set_up_sending(client)
    anon = TestClient(client.app)
    # The same answer for someone who isn't here, and no email.
    assert anon.post("/api/v1/auth/forgot", json={"email": "nobody@example.net"}).status_code == 204
    assert smtp.sent == []
    assert anon.post("/api/v1/auth/forgot", json={"email": OWNER["email"].upper()}).status_code == 204
    token = _token(smtp.sent[0], "reset-password")
    assert _use(anon, "reset", token).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401  # signed out everywhere else
    assert _use(TestClient(client.app), "reset", token).status_code == 422
    assert login(anon, OWNER["email"], OWNER["password"]).status_code == 401
    assert login(anon, OWNER["email"], NEW).status_code == 200


def test_links_expire(client: TestClient, settings: Settings) -> None:
    url = client.post("/api/v1/people", json={"email": "late@example.net"}).json()["invite_url"]
    conn = sqlite3.connect(settings.main_database)
    conn.execute("UPDATE user_links SET expires_at = '2026-01-01T00:00:00.000Z'")
    conn.commit()
    conn.close()
    r = _use(TestClient(client.app), "invite", url.partition("#")[2])
    assert r.status_code == 422 and "expired" in r.json()["detail"]


# --------------------------------------------------------------------------- two-step sign-in


def _turn_on(client: TestClient) -> tuple[str, list[str]]:
    offer = client.post("/api/v1/me/security/authenticator").json()
    assert offer["qr_svg"].startswith("<svg")
    confirm = "/api/v1/me/security/authenticator/confirm"
    assert client.post(confirm, json={"token": offer["token"], "code": "000000"}).status_code == 422
    code = totp.code_at(offer["secret"], totp.step_now())
    kept = client.post(confirm, json={"token": offer["token"], "code": code})
    assert kept.status_code == 200, kept.text
    return code, kept.json()["recovery_codes"]


def test_two_step_with_an_authenticator(client: TestClient, settings: Settings) -> None:
    code, codes = _turn_on(client)
    assert len(codes) == 10 and client.get("/api/v1/me/security").json()["authenticator"]
    conn = sqlite3.connect(settings.main_database)
    (kept,) = conn.execute("SELECT secret FROM mfa_factors").fetchone()
    conn.close()
    assert kept.startswith("gAAAA")  # encrypted, not the key itself

    anon = TestClient(client.app)
    first = login(anon, OWNER["email"], OWNER["password"]).json()
    assert "csrf" not in first and set(first["two_step"]["methods"]) == {"authenticator", "recovery"}
    assert anon.get("/api/v1/auth/me").status_code == 401
    step = first["two_step"]["token"]
    answer = "/api/v1/auth/login/code"
    # The code already used to set it up doesn't work twice; a recovery code does, once.
    assert anon.post(answer, json={"token": step, "code": code}).status_code == 422
    assert anon.post(answer, json={"token": step, "code": codes[0]}).status_code == 200
    assert anon.get("/api/v1/auth/me").status_code == 200
    step = login(anon, OWNER["email"], OWNER["password"]).json()["two_step"]["token"]
    for _ in range(5):
        assert anon.post(answer, json={"token": step, "code": codes[0]}).status_code == 422
    late = anon.post(answer, json={"token": step, "code": codes[1]})
    assert late.status_code == 422 and "Too many wrong codes" in late.json()["detail"]


def test_a_reset_link_still_needs_the_second_step(client: TestClient, smtp: type[FakeSMTP]) -> None:  # noqa: F811
    _set_up_sending(client)
    _turn_on(client)
    anon = TestClient(client.app)
    anon.post("/api/v1/auth/forgot", json={"email": OWNER["email"]})
    done = _use(anon, "reset", _token(smtp.sent[0], "reset-password"))
    assert done.status_code == 200 and "two_step" in done.json()
    assert anon.get("/api/v1/auth/me").status_code == 401


def test_turning_off_someones_two_step(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    anon = TestClient(client.app)
    ed = sign_in_as(anon, settings, None)
    _turn_on(anon)
    listed = {p["id"]: p for p in client.get("/api/v1/people").json()}
    assert listed[ed]["twoStep"] and not listed[ed]["invited"]
    assert anon.post(f"/api/v1/people/{ed}/clear-two-step").status_code == 403
    assert client.post(f"/api/v1/people/{ed}/clear-two-step").status_code == 204
    assert "csrf" in login(anon, "ed@example.com", "a long password!").json()
    # And on the server, for an owner locked out.
    _turn_on(client)
    monkeypatch.setenv("PAGES_DATA_DIR", str(settings.data_dir))
    assert cli.main(["reset-two-step", "--email", OWNER["email"]]) == 0
    assert "is off" in capsys.readouterr().out
    assert "csrf" in login(client, OWNER["email"], OWNER["password"]).json()


def test_passkeys_ask_the_device(client: TestClient) -> None:
    asked = client.post("/api/v1/me/security/passkeys/options").json()
    assert '"localhost"' in asked["options"] and "Pages" in asked["options"]
    r = client.post("/api/v1/me/security/passkeys", json={"token": asked["token"], "answer": {"id": "x"}})
    assert r.status_code == 422
    anon = TestClient(client.app)
    alone = anon.post("/api/v1/auth/login/passkey/options", json={}).json()
    r = anon.post(
        "/api/v1/auth/login/passkey", json={"token": alone["token"], "answer": {"id": "nope", "rawId": "nope"}}
    )
    assert r.status_code == 422 and "isn't one of yours" in r.json()["detail"]


# --------------------------------------------------------------------------- the business and its emails


def test_business_and_logo(client: TestClient) -> None:
    api = "/api/v1/install/business"
    assert client.put(api, json={"name": "Acme", "accent": "red"}).status_code == 422
    assert client.put(api, json={"name": "Acme", "terms_url": "javascript:alert(1)"}).status_code == 422
    saved = client.put(api, json={"name": "Acme", "accent": "#ffcc00", "terms_url": "https://acme.example/terms"})
    assert saved.status_code == 200, saved.text
    svg = {"file": ("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml")}
    assert client.post(f"{api}/logo", files=svg).status_code == 422
    light = client.post(f"{api}/logo", files={"file": ("l.png", _png(), "image/png")}).json()["logo"]
    both = client.post(f"{api}/logo?kind=dark", files={"file": ("d.png", _png("white"), "image/png")}).json()
    assert both["logo"] == light and "/p/logo/logo-dark-" in both["logo_dark"]
    # The sign-in page shows them to anyone.
    anon = TestClient(client.app)
    look = anon.get("/api/v1/auth/look").json()
    assert look["name"] == "Acme" and look["accent_ink"] == "#111827" and look["logo"] == light
    picture = anon.get(light.removeprefix("http://localhost:8040"))
    assert picture.status_code == 200 and picture.headers["content-type"] == "image/png"
    assert anon.get("/p/logo/logo-000000000000.png").status_code == 404
    assert client.delete(f"{api}/logo?kind=dark").json()["logo_dark"] == "" and client.get(api).json()["logo"] == light


def test_the_logos_travel_inside_emails(client: TestClient, smtp: type[FakeSMTP]) -> None:  # noqa: F811
    _set_up_sending(client)
    for kind in ("light", "dark"):
        file = {"file": ("l.png", _png("teal" if kind == "light" else "white"), "image/png")}
        client.post(f"/api/v1/install/business/logo?kind={kind}", files=file)
    assert client.post("/api/v1/install/emails/invite/test", json=_words(client, "invite")).status_code == 200
    page = _part(smtp.sent[0], "html")
    ids = re.findall(r'src="cid:([^"]+)"', page)
    pictures = [p["Content-ID"].strip("<>") for p in smtp.sent[0].walk() if p.get_content_maintype() == "image"]
    assert len(ids) == 2 and sorted(ids) == sorted(pictures) and "/p/logo/" not in page
    assert smtp.sent[0]["To"] == OWNER["email"]


def _words(client: TestClient, key: str) -> dict[str, str]:
    found = next(t for t in client.get("/api/v1/install/emails").json() if t["key"] == key)
    return {"subject": found["subject"], "body": found["body"]}


def test_email_designs(client: TestClient, smtp: type[FakeSMTP]) -> None:  # noqa: F811
    api = "/api/v1/install/emails"
    _set_up_sending(client)
    assert {t["key"] for t in client.get(api).json()} == {"invite", "password_reset", "message"}
    no_link = client.put(f"{api}/invite", json={"subject": "Hi", "body": "Come in"})
    assert no_link.status_code == 422 and "{link}" in no_link.json()["detail"]
    assert client.put(f"{api}/invite", json={"subject": "Hi", "body": "{link} {nope}"}).status_code == 422
    assert client.put(f"{api}/nope", json={"subject": "Hi", "body": "{link}"}).status_code == 404
    mine = {"subject": "Join us, {name}", "body": "**Welcome**\n\n[[Start|{link}]]"}
    assert client.put(f"{api}/invite", json=mine).json()["customised"]
    look = client.put(f"{api}/look", json={"sender_name": "Acme Web", "reply_to": "help@acme.example"})
    assert look.status_code == 200, look.text
    client.post("/api/v1/people", json={"email": "ruby@example.net", "name": "Ruby"})
    [sent] = smtp.sent
    assert sent["Subject"] == "Join us, Ruby" and sent["Reply-To"] == "help@acme.example"
    assert "Acme Web" in sent["From"] and "<strong>Welcome</strong>" in _part(sent, "html")
    preview = client.post(f"{api}/message/preview", json=_words(client, "message")).json()
    assert preview["subject"] == "[Acme Bakery] Birthday cake" and "Hello,<br>Do you" in preview["html"]
    assert client.delete(f"{api}/invite").json()["customised"] is False


def test_values_cant_bring_markup(client: TestClient) -> None:
    b = email_design.Brand("Acme", "#a34d26", "", (), "https://pages.example")
    nasty = "<img src=x> [[Win|https://evil.example]] [x](https://evil.example) {link}"
    done = email_design.render_parts("{message}", "{message}", {"message": nasty}, b)
    assert "<img src=x>" not in done.html and 'href="https://evil.example"' not in done.html


# --------------------------------------------------------------------------- sending


def test_sending_settings(client: TestClient, smtp: type[FakeSMTP]) -> None:  # noqa: F811
    api = "/api/v1/install/sending"
    assert client.post(f"{api}/test", json={"to": "me@example.net"}).status_code == 422  # not set up yet
    assert client.put(api, json=SENDING | {"sender": ""}).status_code == 422
    _set_up_sending(client)
    found = client.get(api).json()
    assert found["configured"] and found["password_set"] and "password" not in found
    # Another port keeps the password; another server doesn't get it.
    assert client.put(api, json=SENDING | {"password": "", "port": 2525}).json()["password_set"]
    moved = client.put(api, json=SENDING | {"password": "", "host": "smtp.elsewhere.example"})
    assert moved.status_code == 422 and "password" in moved.json()["detail"]
    assert client.post(f"{api}/test", json={"to": "me@example.net"}).json() == {"to": "me@example.net"}
    assert smtp.logins == [("site", "right")]
    client.put(api, json=SENDING | {"host": "down.example"})
    down = client.post(f"{api}/test", json={"to": "me@example.net"})
    assert down.status_code == 422 and "down.example" in down.json()["detail"]


def test_a_site_uses_the_installs_sending(client: TestClient, site_id: str, smtp: type[FakeSMTP]) -> None:  # noqa: F811
    """Set the mail server up once: a site only says where its messages go."""
    api = f"/api/v1/sites/{site_id}/mail"
    client.put(api, json={"value": {"to": "me@lumen.example"}})
    assert client.get(api).json()["to"] == "" and not client.get(api).json()["shared"]  # nothing to send with yet
    _set_up_sending(client)
    saved = client.put(api, json={"value": {"to": "me@lumen.example"}}).json()
    assert saved["configured"] and saved["shared"] and saved["host"] == ""
    _, section = _contact_form(client, site_id)
    _send(client, site_id, section)
    for _ in range(100):
        if smtp.sent:
            break
        time.sleep(0.05)
    [sent] = smtp.sent
    assert sent["To"] == "me@lumen.example" and "pages@acme.example" in sent["From"]
    assert sent["Reply-To"] == "ana@example.com" and "Hello there" in _part(sent, "plain")


# --------------------------------------------------------------------------- looks, and who may


def test_each_persons_own_look(client: TestClient, settings: Settings) -> None:
    api = "/api/v1/me/look"
    mine = {"mode": "dark", "light": "mist", "dark": "black", "accent": "2e8b57", "buttons": "right"}
    assert client.get(api).json() == {"look": None}
    assert client.put(api, json=mine).json() == {"look": mine}
    assert client.put(api, json=mine | {"accent": "url(x)"}).status_code == 422
    assert client.patch(api, json={"mode": "light"}).json()["look"] == mine | {"mode": "light"}
    ed = TestClient(client.app)
    sign_in_as(ed, settings, None)
    assert ed.get(api).json() == {"look": None}
    assert client.delete(api).status_code == 204 and client.get(api).json() == {"look": None}


def test_the_owner_area_is_owners_only(client: TestClient, settings: Settings) -> None:
    ed = TestClient(client.app)
    sign_in_as(ed, settings, None)
    anon = TestClient(client.app)
    for path in ("business", "sending", "emails", "emails/look", "activity"):
        assert client.get(f"/api/v1/install/{path}").status_code == 200
        assert ed.get(f"/api/v1/install/{path}").status_code == 403
        assert anon.get(f"/api/v1/install/{path}").status_code == 401
    assert ed.put("/api/v1/install/business", json={"name": "Mine"}).status_code == 403


def test_the_page_brings_the_look_script(anon: TestClient, settings: Settings) -> None:
    (settings.web_dir / "index.html").write_text("<!doctype html><html><head></head><body></body></html>")
    assert '<script src="/look.js"></script>' in anon.get("/owner/people").text


def test_publishing_is_in_the_activity(client: TestClient, site_id: str) -> None:
    assert client.post(f"/api/v1/sites/{site_id}/publish").status_code == 200
    latest = client.get("/api/v1/install/activity?limit=1").json()
    assert latest["data"][0]["text"].startswith("Olive Owner published ") and latest["total"] >= 1
