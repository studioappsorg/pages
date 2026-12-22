"""Contact forms and email (0.19)."""

import smtplib
from email.message import EmailMessage
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient
from test_domains import _site, edge, owner  # noqa: F401 (fixtures)

from studioapps.pages import forms
from studioapps.pages.config import Settings


@pytest.fixture(autouse=True)
def _fresh_limits() -> None:
    forms._recent.clear()


class FakeSMTP:
    sent: ClassVar[list[EmailMessage]] = []
    logins: ClassVar[list[tuple[str, str]]] = []

    def __init__(self, host: str, port: int, timeout: int = 0, **_: Any) -> None:
        if host == "down.example":
            raise OSError("Connection refused")
        self.host = host

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *_: Any) -> None:
        pass

    def starttls(self, **_: Any) -> None:
        pass

    def login(self, user: str, password: str) -> None:
        if password != "right":
            raise smtplib.SMTPAuthenticationError(535, b"no")
        FakeSMTP.logins.append((user, password))

    def send_message(self, message: EmailMessage) -> None:
        FakeSMTP.sent.append(message)


@pytest.fixture
def smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.sent, FakeSMTP.logins = [], []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def _contact_form(client: TestClient, site_id: str, **values: Any) -> tuple[str, str]:
    api = f"/api/v1/sites/{site_id}"
    page = next(p for p in client.get(f"{api}/pages").json() if p["slug"] == "/")
    section = client.post(
        f"{api}/pages/{page['id']}/sections", json={"component": "core/contact-form", "values": values}
    ).json()
    return page["id"], section["id"]


def _send(client: TestClient, site_id: str, section: str, **fields: str) -> Any:
    form = {
        "_section": section,
        "website": "",
        "name": "Ana",
        "email": "ana@example.com",
        "message": "Hello there",
        **fields,
    }
    return client.post(f"/site/{site_id}/_ps/form", data=form, follow_redirects=False)


def test_a_message_is_kept_and_the_visitor_thanked(client: TestClient, site_id: str) -> None:
    _, section = _contact_form(client, site_id, showPhone=True)
    html = client.get(f"/site/{site_id}/").text
    assert f'<form class="cf__form" method="post" action="/site/{site_id}/_ps/form">' in html
    assert f'<input type="hidden" name="_section" value="{section}">' in html
    assert f'id="sent-{section}"' in html and 'name="phone"' in html and 'name="subject"' not in html

    r = _send(client, site_id, section, phone="0400 000 000", subject="ignored: not asked for")
    assert r.status_code == 303 and r.headers["location"] == f"/site/{site_id}#sent-{section}"
    listed = client.get(f"/api/v1/sites/{site_id}/messages").json()
    assert listed["unread"] == 1 and listed["mail"] is False
    [message] = listed["messages"]
    assert message["fields"] == {
        "name": "Ana",
        "email": "ana@example.com",
        "phone": "0400 000 000",
        "message": "Hello there",
    }
    assert message["page"] == "/" and message["read"] is False and message["emailed"] == ""
    # Anyone can send one, signed in or not, without the editor's security token.
    stranger = TestClient(client.app).post(f"/site/{site_id}/_ps/form", follow_redirects=False,
                                           data={"_section": section, "name": "Bo", "email": "bo@example.com", "message": "Hi"})  # fmt: skip
    assert stranger.status_code == 303
    client.delete(
        f"/api/v1/sites/{site_id}/messages/{client.get(f'/api/v1/sites/{site_id}/messages').json()['messages'][0]['id']}"
    )
    api = f"/api/v1/sites/{site_id}/messages/{message['id']}"
    assert client.patch(api, json={"read": True}).json() == {"read": True, "unread": 0}
    assert (
        client.delete(api).status_code == 204
        and client.get(f"/api/v1/sites/{site_id}/messages").json()["messages"] == []
    )


def test_spam_and_mistakes_are_kept_out(client: TestClient, site_id: str) -> None:
    _, section = _contact_form(client, site_id)
    bot = _send(client, site_id, section, website="https://spam.example")
    assert bot.headers["location"].endswith(f"#sent-{section}")  # thanked, but nothing kept
    assert _send(client, site_id, section, email="not-an-address").headers["location"].endswith(f"#error-{section}")
    assert _send(client, site_id, section, name="").headers["location"].endswith(f"#error-{section}")
    assert client.get(f"/api/v1/sites/{site_id}/messages").json()["messages"] == []
    for _ in range(5):
        assert _send(client, site_id, section).headers["location"].endswith("#sent-" + section)
    assert _send(client, site_id, section).headers["location"].endswith(f"#error-{section}")  # five in ten minutes
    assert _send(client, site_id, "sec_nope").status_code == 404


def test_email_settings_and_sending(client: TestClient, site_id: str, smtp: type[FakeSMTP]) -> None:
    api = f"/api/v1/sites/{site_id}/mail"
    assert client.get(api).json()["configured"] is False
    bad = {"host": "smtp.example.com", "port": 587, "security": "starttls", "from": "site@lumen.example", "to": "nope"}
    assert client.put(api, json={"value": bad}).status_code == 422
    good = {**bad, "to": "gavin@lumen.example", "username": "site", "password": "right"}
    saved = client.put(api, json={"value": good}).json()
    assert saved["configured"] and saved["hasPassword"] and "password" not in saved
    # Changing other settings keeps the password.
    client.put(api, json={"value": {**good, "password": "", "port": 2525}})
    assert client.post(f"{api}/test").json() == {"sent": True, "to": "gavin@lumen.example"}
    assert smtp.logins == [("site", "right")] and smtp.sent[0]["To"] == "gavin@lumen.example"

    _, section = _contact_form(client, site_id, showSubject=True)
    _send(client, site_id, section, subject="Dials")
    import time

    for _ in range(50):  # emailed in the background
        if len(smtp.sent) == 2:
            break
        time.sleep(0.05)
    sent = smtp.sent[1]
    assert sent["Subject"] == "[Lumen] Dials" and sent["Reply-To"] == "ana@example.com"
    text, page = (sent.get_body((kind,)).get_content() for kind in ("plain", "html"))  # type: ignore[union-attr]
    assert "Hello there" in text and "Name: Ana" in text and f"/messages?site={site_id}" in text
    assert "Hello there" in page and "prefers-color-scheme: dark" in page and "Lumen" in page
    for _ in range(50):
        if client.get(f"/api/v1/sites/{site_id}/messages").json()["messages"][0]["emailed"]:
            break
        time.sleep(0.05)
    assert client.get(f"/api/v1/sites/{site_id}/messages").json()["messages"][0]["emailed"] == "sent"

    client.put(api, json={"value": {**good, "password": "wrong"}})
    assert "didn't accept the username and password" in client.post(f"{api}/test").json()["error"]
    client.put(api, json={"value": {**good, "host": "down.example"}})
    assert "Couldn't send through down.example:587" in client.post(f"{api}/test").json()["error"]
    # Without a server, messages still arrive in Messages.
    client.put(api, json={"value": {"host": ""}})
    assert client.get(api).json()["configured"] is False


def test_forms_on_the_sites_own_domain(owner: TestClient, edge: Settings) -> None:  # noqa: F811
    site = _site(owner)
    owner.put(f"/api/v1/sites/{site}/domain", json={"domain": "lumen.example"})
    _, section = _contact_form(owner, site)
    owner.post(f"/api/v1/sites/{site}/publish")
    visitor = TestClient(owner.app)
    host = {"Host": "lumen.example"}
    page = visitor.get("/", headers=host).text
    assert '<form class="cf__form" method="post" action="./_ps/form">' in page
    r = visitor.post("/_ps/form", headers=host, follow_redirects=False,
                     data={"_section": section, "name": "Ana", "email": "ana@example.com", "message": "From the site"})  # fmt: skip
    assert r.status_code == 303 and r.headers["location"] == f"/#sent-{section}"
    assert owner.get(f"/api/v1/sites/{site}/messages").json()["messages"][0]["fields"]["message"] == "From the site"
    assert visitor.post("/_ps/form", headers=host, data={"_section": "x"}).status_code == 404


def test_people_list_for_bring_in(client: TestClient, site_id: str, settings: Settings) -> None:
    """StudioHub F10: everyone who sent a message, once each by email, newest details first."""
    from studioapps.pages import bringin as people

    _, section = _contact_form(client, site_id, showPhone=True)
    _send(client, site_id, section, name="Ana Old", phone="1")
    forms._recent.clear()
    _send(client, site_id, section, name="Ana", email="ANA@example.com", phone="0400 000 000")
    forms._recent.clear()
    _send(client, site_id, section, name="Bo", email="bo@example.com")
    listed = people.people_list(settings, {"limit": 1})
    assert listed["people"] == [{"email": "ana@example.com", "name": "Ana", "phone": "0400 000 000"}]
    rest = people.people_list(settings, {"after": listed["next"]})
    assert [p["email"] for p in rest["people"]] == ["bo@example.com"] and rest["next"] is None
