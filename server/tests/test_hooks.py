"""Hooks and what packs can add besides sections (0.20)."""

import hashlib
import hmac
import io
import json
import threading
import time
import zipfile
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from conftest import sign_in_as
from fastapi.testclient import TestClient

from studioapps.pages.config import Settings
from studioapps.pages.sites import site_db


class Receiver:
    """A program listening for hooks, on this computer."""

    def __init__(self) -> None:
        self.got: list[dict[str, Any]] = []
        self.answer = 204
        me = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                me.got.append({"headers": dict(self.headers), "body": body, "path": self.path})
                self.send_response(me.answer)
                self.end_headers()

            def log_message(self, *args: Any) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def wait(self, count: int = 1) -> list[dict[str, Any]]:
        for _ in range(100):
            if len(self.got) >= count:
                return self.got
            time.sleep(0.05)
        raise AssertionError(
            f"expected {count} hook calls, got {[c['headers'].get('X-Pages-Event') for c in self.got]}"
        )


@pytest.fixture
def receiver() -> Iterator[Receiver]:
    r = Receiver()
    yield r
    r.server.shutdown()


def _hooks(client: TestClient, site_id: str, *hooks: dict[str, Any]) -> Any:
    return client.put(f"/api/v1/sites/{site_id}/hooks", json={"hooks": list(hooks)})


def _signed(call: dict[str, Any], secret: str) -> bool:
    want = "sha256=" + hmac.new(secret.encode(), call["body"], hashlib.sha256).hexdigest()
    return hmac.compare_digest(call["headers"]["X-Pages-Signature"], want)


def test_hooks_are_checked_and_their_secrets_kept(client: TestClient, site_id: str) -> None:
    for bad, why in (({"event": "deleted", "url": "https://x.example"}, "event"),
                     ({"event": "published", "url": "http://x.example/hook"}, "https://"),
                     ({"event": "published", "url": "ftp://x.example"}, "address")):  # fmt: skip
        r = _hooks(client, site_id, bad)
        assert r.status_code == 409 and why in r.text, r.text
    made = _hooks(client, site_id, {"event": "published", "url": "https://deploy.example/in", "name": "Deploy"})
    hook = made.json()["hooks"][0]
    assert hook["hasSecret"] and len(hook["secret"]) > 20  # made for it, shown this once
    listed = client.get(f"/api/v1/sites/{site_id}/hooks").json()
    assert "secret" not in listed["hooks"][0] and listed["events"] == ["published", "message", "saved"]
    # Saved again without a secret, it keeps the one it has.
    again = _hooks(client, site_id, {"id": hook["id"], "event": "published", "url": "https://deploy.example/in"})
    assert "secret" not in again.json()["hooks"][0] and again.json()["hooks"][0]["name"] == "deploy.example"


def test_publishing_tells_the_hook_and_offers_the_files(
    client: TestClient, settings: Settings, site_id: str, receiver: Receiver
) -> None:
    _hooks(client, site_id, {"event": "published", "url": receiver.url + "/deploy", "secret": "s3cret"})
    assert client.post(f"/api/v1/sites/{site_id}/publish").status_code == 200
    call = receiver.wait()[0]
    assert call["path"] == "/deploy" and call["headers"]["X-Pages-Event"] == "published" and _signed(call, "s3cret")
    sent = json.loads(call["body"])
    assert sent["event"] == "published" and sent["site"]["id"] == site_id and sent["pages"] >= 1
    assert sent["archive"].startswith(settings.base_url + "/_ps/archive/") and sent["archiveExpires"] == 3600
    # The link gives the published files, without signing in.
    signed_in = dict(client.cookies)
    client.cookies.clear()
    zipped = client.get(sent["archive"].removeprefix(settings.base_url))
    assert zipped.status_code == 200 and zipped.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(zipped.content)).namelist()
    assert "index.html" in names and "robots.txt" in names and not any(n.startswith(".pages-") for n in names)
    assert client.get("/_ps/archive/nope.zip").status_code == 404
    client.cookies.update(signed_in)
    # How it went shows in Settings.
    for _ in range(50):
        last = client.get(f"/api/v1/sites/{site_id}/hooks").json()["hooks"][0]["last"]
        if last:
            break
        time.sleep(0.05)
    assert last["status"] == 204 and last["error"] is None  # type: ignore[index]


def test_messages_and_changes_are_told_too(
    client: TestClient, settings: Settings, site_id: str, receiver: Receiver
) -> None:
    api = f"/api/v1/sites/{site_id}"
    with site_db(settings, site_id) as conn:
        conn.execute("DELETE FROM versions")  # nothing kept in the last ten minutes, so a change is told
    _hooks(client, site_id, {"event": "message", "url": receiver.url, "secret": "m"},
           {"event": "saved", "url": receiver.url + "/saved", "secret": "s"})  # fmt: skip
    home = next(p for p in client.get(f"{api}/pages").json() if p["slug"] == "/")
    section = client.post(f"{api}/pages/{home['id']}/sections", json={"component": "core/contact-form"}).json()
    form = {"_section": section["id"], "website": "", "name": "Ana", "email": "ana@example.com", "message": "Hi there"}
    client.post(f"/site/{site_id}/_ps/form", data=form, follow_redirects=False)
    calls = receiver.wait(2)  # the section added (saved), then the message
    by = {c["headers"]["X-Pages-Event"]: json.loads(c["body"]) for c in calls}
    assert by["message"]["message"]["fields"]["email"] == "ana@example.com" and by["message"]["message"]["page"] == "/"
    assert by["saved"] == {**by["saved"], "what": "page", "id": home["id"]}
    # The contract 2 event, the same one StudioHub gets (StudioHub design §6.8).
    message = by["message"]
    assert message["type"] == "message.received" and message["id"].startswith("message-msg")
    assert message["data"]["email"] == "ana@example.com" and message["data"]["message"] == "Hi there"
    assert message["data"]["name"] == "Ana" and message["data"]["site"]["id"] == site_id
    assert message["actor"] == {"type": "visitor", "email": "ana@example.com", "name": "Ana"}
    assert message["account"] is None and by["saved"]["type"] == "page.saved"
    # A ping from Settings → Hooks says how it went.
    hook = client.get(f"{api}/hooks").json()["hooks"][0]
    receiver.answer = 500
    tried = client.post(f"{api}/hooks/try", json={"id": hook["id"]}).json()
    assert tried == {"ok": False, "status": 500, "message": "It answered 500."}


def test_hooks_are_for_managers(client: TestClient, settings: Settings, site_id: str) -> None:
    sign_in_as(client, settings, "editor", site_id)
    assert client.get(f"/api/v1/sites/{site_id}/hooks").status_code == 200
    assert _hooks(client, site_id).status_code == 403
    sign_in_as(client, settings, "author", site_id, email="au@example.com")
    assert client.get(f"/api/v1/sites/{site_id}/hooks").status_code == 403


def _pack(**pack_json: Any) -> bytes:
    files: dict[str, Any] = {
        "pack.json": {"format": "studiopack/1", "id": "com.example.packs.astro", "name": "Astro pack",
                      "version": "1.0.0", "author": {"name": "Acme"}, "license": "MIT", **pack_json},
        "sign/type.json": {"id": "astro/sign-card", "version": "1.0.0", "name": "Sign card", "category": "Content",
                           "fields": [{"key": "sign", "type": "astro/sign", "label": "Sign"},
                                      {"key": "note", "type": "text"}], "variations": ["standard"]},
        "sign/section.html": '<section class="sc"><p>{{sign}}</p></section>',
        "sign/section.css": "& .sc { color: var(--ps-text); }",
        "sign/variations/standard/variation.json": {"name": "Standard"},
    }  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content if isinstance(content, str) else json.dumps(content))
    return buf.getvalue()


SIGNS = {"id": "astro/sign", "base": "select", "options": ["Aries", "Taurus", "Gemini"], "help": "Sun sign"}
COPY = {"id": "copy", "name": "Copy to my host", "event": "published", "url": "https://deploy.example/pages",
        "description": "Sends the published files to your host."}  # fmt: skip


def test_packs_bring_field_types_and_hooks(client: TestClient, site_id: str) -> None:
    review = client.post(
        "/api/v1/packs/upload", files={"file": ("p.zip", _pack(fieldTypes=[SIGNS], hooks=[COPY]), "application/zip")}
    ).json()
    assert review["pack"]["fieldTypes"] == [{"id": "astro/sign", "base": "select"}]
    assert review["pack"]["hooks"] == [{"id": "com.example.packs.astro:copy", "name": "Copy to my host",
                                        "event": "published"}]  # fmt: skip
    client.post(f"/api/v1/packs/pending/{review['token']}/install", json={"approve_scripts": False})
    palette = client.get(f"/api/v1/sites/{site_id}/components").json()
    sign = next(t for t in palette if t["id"] == "astro/sign-card")
    field = next(f for f in sign["fields"] if f["key"] == "sign")
    assert field == {"key": "sign", "type": "select", "label": "Sign", "options": ["Aries", "Taurus", "Gemini"],
                     "help": "Sun sign", "fieldType": "astro/sign"}  # fmt: skip
    presets = client.get(f"/api/v1/sites/{site_id}/hooks").json()["presets"]
    assert presets == [{**COPY, "id": "com.example.packs.astro:copy", "help": "", "pack": "Astro pack"}]


def test_packs_field_types_and_hooks_are_checked(client: TestClient) -> None:
    def problems(**pack_json: Any) -> str:
        r = client.post("/api/v1/packs/upload", files={"file": ("p.zip", _pack(**pack_json), "application/zip")})
        return r.text

    assert "needs an id like acme/sign" in problems(fieldTypes=[{**SIGNS, "id": "sign"}])
    assert "needs a base" in problems(fieldTypes=[{**SIGNS, "base": "list"}])
    assert "must start https://" in problems(fieldTypes=[SIGNS], hooks=[{**COPY, "url": "http://x.example"}])
    assert "event should be one of" in problems(fieldTypes=[SIGNS], hooks=[{**COPY, "event": "deleted"}])
