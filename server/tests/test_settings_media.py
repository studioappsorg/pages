import io
import sqlite3

from fastapi.testclient import TestClient
from PIL import Image

from studioapps.pages import auth
from studioapps.pages.config import Settings


def _png(width: int = 2000, height: int = 1000, color: str = "#a34d26") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, "PNG")
    return buf.getvalue()


def _jpeg_with_gps() -> bytes:
    image = Image.new("RGB", (800, 600), "#336699")
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # camera make
    exif[0x8825] = {1: "S", 2: (31.0, 57.0, 0.0)}  # GPS
    exif[0x0112] = 6  # rotated: should come out 600 x 800
    buf = io.BytesIO()
    image.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def _upload(client: TestClient, site_id: str, data: bytes, name: str = "photo.png", alt: str = "") -> dict:  # type: ignore[type-arg]
    r = client.post(f"/api/v1/sites/{site_id}/media", files={"file": (name, data)}, data={"alt": alt})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


# --------------------------------------------------------------------------- theme


def test_theme_is_normalised_when_saved(client: TestClient, site_id: str) -> None:
    theme = client.get(f"/api/v1/sites/{site_id}/theme").json()
    assert theme["theme"]["colors"]["light"]["accent"] == "#A34D26" and "Inter" in theme["fonts"]
    r = client.put(
        f"/api/v1/sites/{site_id}/theme",
        json={
            "value": {
                "colors": {"light": {"accent": "#2255aa", "bg": "nope"}},
                "radius": "4px",
                "spacing": "airy",
                "evil": "x",
                "fonts": {"heading": "Lora"},
            }
        },
    )
    saved = r.json()["theme"]
    assert saved["colors"]["light"]["accent"] == "#2255aa"
    assert saved["colors"]["light"]["bg"] == "#F4EFE6"  # bad value → default
    assert saved["radius"] == "4px" and saved["spacing"] == "airy" and "evil" not in saved
    html = client.get(f"/api/v1/sites/{site_id}/preview/home").text
    assert "--ps-accent: #2255aa;" in html and '"Lora"' in html


def test_trying_a_theme_in_the_preview_does_not_save_it(client: TestClient, site_id: str) -> None:
    body = {"page": "home", "theme": {"colors": {"light": {"accent": "#00ff00"}}}}
    assert "--ps-accent: #00ff00;" in client.post(f"/api/v1/sites/{site_id}/preview", json=body).text
    assert "--ps-accent: #00ff00;" not in client.get(f"/api/v1/sites/{site_id}/preview/home").text


def test_only_owners_change_the_theme(client: TestClient, settings: Settings, site_id: str) -> None:
    conn = sqlite3.connect(settings.main_database)
    conn.row_factory = sqlite3.Row
    auth.create_user(conn, "ed@example.com", "Ed", "editor password!", "user")
    conn.commit()
    client.cookies.clear()
    r = client.post("/api/v1/auth/login", json={"email": "ed@example.com", "password": "editor password!"})
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    assert client.put(f"/api/v1/sites/{site_id}/theme", json={"value": {}}).status_code == 403
    assert client.put(f"/api/v1/sites/{site_id}/globals/schema", json={"value": []}).status_code == 403
    g = client.get(f"/api/v1/sites/{site_id}/globals").json()["globals"]
    assert client.put(f"/api/v1/sites/{site_id}/globals", json={"value": g}).status_code == 200


# --------------------------------------------------------------------------- site values


def test_navigation_and_name(client: TestClient, site_id: str) -> None:
    url = f"/api/v1/sites/{site_id}/globals"
    g = client.get(url).json()["globals"]
    g["siteName"] = "Lumen Studio"
    g["nav"] = [
        {"label": "About us", "page": "about"},
        {"label": "Docs", "link": "https://example.com"},
        {"label": "Bad", "link": "javascript:alert(1)"},
    ]
    assert client.put(url, json={"value": g}).status_code == 409
    g["nav"].pop()
    g["nav"].append({"label": "Gone", "page": "nope"})
    assert client.put(url, json={"value": g}).status_code == 409
    g["nav"].pop()
    assert client.put(url, json={"value": g}).status_code == 200
    html = client.get(f"/site/{site_id}/").text
    assert ">About us</a>" in html and 'href="https://example.com"' in html and "<title>Lumen" in html
    assert client.get("/api/v1/sites").json()[0]["name"] == "Lumen Studio"
    assert client.put(url, json={"value": g | {"siteName": " "}}).status_code == 409


def test_custom_site_values(client: TestClient, site_id: str) -> None:
    schema = [
        {"key": "hostedLimit", "type": "number", "label": "Daily limit"},
        {"key": "notice", "type": "markdown", "label": "Notice"},
    ]
    assert client.put(f"/api/v1/sites/{site_id}/globals/schema", json={"value": schema}).status_code == 200
    bad = [{"key": "nav", "type": "text"}]
    assert client.put(f"/api/v1/sites/{site_id}/globals/schema", json={"value": bad}).status_code == 409
    g = client.get(f"/api/v1/sites/{site_id}/globals").json()["globals"]
    g |= {"hostedLimit": "200", "notice": "**Free** <script>x</script>"}
    saved = client.put(f"/api/v1/sites/{site_id}/globals", json={"value": g}).json()["globals"]
    assert saved["hostedLimit"] == 200
    # People can use them in their own text; the value goes in as plain text.
    text = {
        "heading": "Up to {{globals.hostedLimit}} a day",
        "body": "Limit: **{{ globals.hostedLimit }}**{{globals.x}}",
    }
    secs = [{"component": "core/text", "values": text}, {"component": "core/cta", "values": {"heading": "{{#if x}}"}}]
    html = client.post(f"/api/v1/sites/{site_id}/preview", json={"page": "about", "sections": secs}).text
    assert "Up to 200 a day" in html and "Limit: <strong>200</strong>" in html
    assert "{{#if x}}" in html  # no other template syntax runs


# --------------------------------------------------------------------------- media


def test_upload_makes_webp_and_smaller_copies(client: TestClient, settings: Settings, site_id: str) -> None:
    item = _upload(client, site_id, _png(3000, 1500), "Big Banner!!.png", alt="A banner")
    assert item["path"].startswith("media/med_") and item["path"].endswith(".webp")
    assert item["width"] == 2400 and item["height"] == 1200 and item["name"] == "Big Banner"
    assert [v["width"] for v in item["variants"]] == [480, 960, 1600]
    folder = settings.sites_dir / site_id
    for path in [item["path"], *(v["path"] for v in item["variants"])]:
        assert (folder / path).is_file()
    r = client.get(f"/site/{site_id}/{item['path']}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"


def test_metadata_is_stripped_and_rotation_applied(client: TestClient, settings: Settings, site_id: str) -> None:
    item = _upload(client, site_id, _jpeg_with_gps(), "phone.jpg")
    assert (item["width"], item["height"]) == (600, 800)
    data = (settings.sites_dir / site_id / item["path"]).read_bytes()
    assert b"SecretCam" not in data
    with Image.open(io.BytesIO(data)) as im:
        assert not im.getexif()


def test_non_images_are_refused(client: TestClient, site_id: str) -> None:
    for data, name in [(b"<svg onload=alert(1)>", "x.svg"), (b"MZ\x90\x00", "x.png"), (b"%PDF-1.7", "x.pdf")]:
        r = client.post(f"/api/v1/sites/{site_id}/media", files={"file": (name, data)})
        assert r.status_code == 422


def test_library_images_render_responsively(client: TestClient, site_id: str) -> None:
    item = _upload(client, site_id, _png(2000, 1000), alt="Our studio")
    secs = [{"id": "s1", "component": "core/image", "values": {"image": item["path"], "alt": ""}}]
    html = client.post(f"/api/v1/sites/{site_id}/preview", json={"page": "about", "sections": secs}).text
    base = f"/site/{site_id}/media/{item['id']}"
    assert f'srcset="{base}-480.webp 480w, {base}-960.webp 960w, {base}-1600.webp 1600w, {base}.webp 2000w"' in html
    assert 'width="2000" height="1000"' in html and 'alt="Our studio"' in html


def test_alt_text_usage_and_delete(client: TestClient, settings: Settings, site_id: str) -> None:
    item = _upload(client, site_id, _png(1000, 500))
    url = f"/api/v1/sites/{site_id}/media/{item['id']}"
    assert client.patch(url, json={"alt": "  Sunrise over the hills "}).json()["alt"] == "Sunrise over the hills"
    assert client.get(f"{url}/usage").json() == []
    section = client.get(f"/api/v1/sites/{site_id}/pages/about").json()["sections"][1]
    client.patch(f"/api/v1/sites/{site_id}/sections/{section['id']}", json={"values": {"image": item["path"]}})
    assert [u["id"] for u in client.get(f"{url}/usage").json()] == ["about"]
    listed = client.get(f"/api/v1/sites/{site_id}/media").json()
    assert [m["id"] for m in listed] == [item["id"]]
    assert client.delete(url).status_code == 204
    assert not (settings.sites_dir / site_id / item["path"]).exists()
    assert client.get(f"{url}/usage").status_code == 404


# --------------------------------------------------------------------------- presets


def test_presets(client: TestClient, site_id: str) -> None:
    url = f"/api/v1/sites/{site_id}/presets"
    body = {"name": "Our CTA", "component": "core/cta", "values": {"heading": "Talk to us"}}
    preset = client.post(url, json=body).json()
    assert preset["name"] == "Our CTA" and preset["values"]["heading"] == "Talk to us"
    assert client.post(url, json=body | {"component": "core/nope"}).status_code == 422
    assert client.post(url, json=body | {"variant": "bogus"}).status_code == 422
    assert [p["id"] for p in client.get(url).json()] == [preset["id"]]
    assert client.delete(f"{url}/{preset['id']}").status_code == 204
    assert client.delete(f"{url}/{preset['id']}").status_code == 404
