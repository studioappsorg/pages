import io
import json
import re
import zipfile
from pathlib import Path

from conftest import sign_in_as
from fastapi.testclient import TestClient
from PIL import Image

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
    sign_in_as(client, settings, "editor", site_id)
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


def test_media_folders(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}"

    def make(name: str, parent: str | None = None, status: int = 201) -> dict:  # type: ignore[type-arg]
        r = client.post(f"{base}/media-folders", json={"name": name, "parent": parent})
        assert r.status_code == status, r.text
        return r.json()  # type: ignore[no-any-return]

    team, products = make("Team"), make("  Products ")
    assert products["name"] == "Products" and products["parent"] is None
    year = make("2026", team["id"])
    assert year["parent"] == team["id"]
    make("team", None, 422)  # the same name in the same place
    make("Team", products["id"])  # fine somewhere else
    make(" / ", None, 422)
    make("Lost", "fol_aaaaaaaaaaaa", 404)

    # Upload into a folder, then move it out: its address stays the same.
    file = {"file": ("me.png", _png(300, 100), "image/png")}
    item = client.post(f"{base}/media", files=file, data={"folder": year["id"]}).json()
    assert item["folder"] == year["id"]
    assert client.post(f"{base}/media", files=file, data={"folder": "fol_aaaaaaaaaaaa"}).status_code == 404
    top = client.patch(f"{base}/media/{item['id']}", json={"folder": ""}).json()
    assert top["folder"] is None and top["path"] == item["path"]
    assert client.patch(f"{base}/media/{item['id']}", json={"name": "Me"}).json()["folder"] is None
    client.patch(f"{base}/media/{item['id']}", json={"folder": year["id"]})

    # Folders move and are renamed, but never into themselves or too deep.
    edit = f"{base}/media-folders/"
    assert client.patch(edit + team["id"], json={"parent": year["id"]}).status_code == 422
    assert client.patch(edit + team["id"], json={"parent": team["id"]}).status_code == 422
    assert client.patch(edit + year["id"], json={"name": "This year"}).json() == {**year, "name": "This year"}
    chain = [make("d1")["id"]]
    for n in range(2, 7):
        chain.append(make(f"d{n}", chain[-1])["id"])
    make("d7", chain[-1], 422)
    assert client.patch(edit + team["id"], json={"parent": chain[4]}).status_code == 422  # it holds a folder
    assert client.patch(edit + team["id"], json={"parent": chain[3]}).status_code == 200
    assert client.patch(edit + team["id"], json={"parent": ""}).json()["parent"] is None

    # Deleting one keeps what's in it, one folder up.
    make("This year")
    assert client.delete(edit + team["id"]).status_code == 204
    kept = {f["id"]: f for f in client.get(f"{base}/media-folders").json()}
    assert team["id"] not in kept and kept[year["id"]] == {"id": year["id"], "name": "This year 2", "parent": None}
    assert client.delete(edit + year["id"]).status_code == 204
    found = next(m for m in client.get(f"{base}/media").json() if m["id"] == item["id"])
    assert found["folder"] is None


def test_no_section_crops_images() -> None:
    """Images show whole: no built-in section, starter or the base styles cut their edges off."""
    root = Path(__file__).resolve().parents[2]
    files = [*root.glob("core-sections/**/*.css"), *root.glob("starter-templates/*/template.json")]
    files.append(root / "server/studioapps/pages/render/base.css")
    assert len(files) > 40
    for file in files:
        text = file.read_text(encoding="utf-8")
        assert "object-fit: cover" not in text and "background-size: cover" not in text, file


def test_dark_versions_of_images(client: TestClient, site_id: str) -> None:
    """An image's dark version follows it everywhere, with its own sizes, and goes when it's deleted."""
    base = f"/api/v1/sites/{site_id}"

    def up(name: str, w: int, h: int, alt: str = "") -> dict:  # type: ignore[type-arg]
        r = client.post(f"{base}/media", files={"file": (name, _png(w, h), "image/png")}, data={"alt": alt})
        return r.json()  # type: ignore[no-any-return]

    day, night, plain = up("day.png", 1200, 400, "A view"), up("night.png", 700, 500), up("plain.png", 100, 100)
    pair = {"image": day["path"], "dark": night["path"]}
    assert client.put(f"{base}/dark-images", json=pair).json() == {day["path"]: night["path"]}
    for bad in (
        {**pair, "dark": day["path"]},
        {**pair, "dark": "media/med_gone.webp"},
        {**pair, "dark": "javascript:alert(1)"},
        {**pair, "image": "media/../x.webp"},
    ):
        assert client.put(f"{base}/dark-images", json=bad).status_code == 422

    def draw(component: str, values: dict, variant: str | None = None) -> str:  # type: ignore[type-arg]
        section = {"id": "sec_test", "component": component, "variant": variant, "values": values}
        r = client.post(f"{base}/preview", json={"page": "home", "sections": [section]})
        assert r.status_code == 200, r.text
        return r.text.split("<body", 1)[1]

    html = draw("core/gallery", {"images": [day["path"], plain["path"]]})
    images = re.findall(r"<img[^>]*>", html)
    light, dark, other = images
    assert 'class="ps-only-light"' in light and f"/{day['path']}" in light and 'width="1200" height="400"' in light
    assert 'class="ps-only-dark"' in dark and f"/{night['path']}" in dark and 'width="700" height="500"' in dark
    assert day["id"] not in dark and 'alt="A view"' in dark and 'loading="lazy"' in dark
    assert "ps-only" not in other
    # A logo keeps its class and its one size; the brand's own pair isn't doubled.
    nav = re.findall(r"<img[^>]*>", draw("core/nav", {"logo": day["path"]}))
    assert ['class="ps-logo ps-only-light"' in nav[0], 'class="ps-logo ps-only-dark"' in nav[1]] == [True, True]
    assert 'height="32"' in nav[1] and "width=" not in nav[1]
    theme = client.get(f"{base}/theme").json()["theme"]
    client.put(f"{base}/theme", json={"value": {**theme, "logo": {"main": day["path"], "dark": plain["path"]}}})
    assert len(re.findall(r"<img[^>]*>", draw("core/nav", {}))) == 2

    used = client.get(f"{base}/media/{night['id']}/usage").json()
    assert used[-1]["title"] == "Dark version of day"
    client.delete(f"{base}/media/{night['id']}")
    assert client.get(f"{base}/dark-images").json() == {}
    client.put(f"{base}/dark-images", json={**pair, "dark": plain["path"]})
    assert client.put(f"{base}/dark-images", json={**pair, "dark": ""}).json() == {}


def test_a_template_takes_its_dark_images_along(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}"
    file = {"file": ("a.png", _png(300, 200), "image/png")}
    day, night = (client.post(f"{base}/media", files=file).json() for _ in range(2))
    section = next(s for s in client.get(f"{base}/pages/home").json()["sections"] if s["component"] == "core/hero")
    client.patch(f"{base}/sections/{section['id']}", json={"values": {**section["values"], "image": day["path"]}})
    client.put(f"{base}/dark-images", json={"image": day["path"], "dark": night["path"]})
    body = {"id": "com.example.templates.dark", "name": "Dark", "version": "1.0.0", "with_content": True}
    zipped = client.post(f"{base}/export", json=body)
    assert zipped.status_code == 200, zipped.text
    with zipfile.ZipFile(io.BytesIO(zipped.content)) as zf:
        data = json.loads(zf.read("template.json"))
        assert data["darkImages"] == {f"assets/{day['path']}": f"assets/{night['path']}"}
        assert f"assets/{night['path']}" in zf.namelist()
    r = client.post("/api/v1/templates/upload", files={"file": ("t.zip", zipped.content, "application/zip")})
    assert r.status_code in (200, 201), r.text
    made = client.post("/api/v1/sites", json={"template": "com.example.templates.dark"}).json()["id"]
    assert client.get(f"/api/v1/sites/{made}/dark-images").json() == data["darkImages"]
