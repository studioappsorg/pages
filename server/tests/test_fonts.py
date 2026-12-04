"""The brand's fonts: Google fonts from Fontsource, uploads, and how they reach published pages."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest
from conftest import sign_in_as
from fastapi.testclient import TestClient

from studioapps.pages import fonts
from studioapps.pages.config import Settings
from studioapps.pages.render import webfonts
from studioapps.pages.render.theme import font_preloads, theme_css

STARTER_FONT = Path(__file__).parents[2] / "starter-templates" / "quiet" / "assets" / "fonts" / "dm-sans.woff2"


class FakeNet:
    """Stands in for the internet: the CDN (on or off) and the npm registry's tarballs."""

    def __init__(self, cdn: bool = True) -> None:
        self.cdn = cdn
        self.asked: list[str] = []

    @staticmethod
    def font(name: str) -> bytes:
        return b"wOF2" + name.encode()

    def __call__(self, url: str, limit: int) -> bytes:
        self.asked.append(url)
        if url.startswith(fonts.CDN):
            if not self.cdn:
                raise OSError("blocked")
            return self.font(url.rsplit("/", 1)[1])
        if url.endswith("/latest"):
            package = url.removeprefix(fonts.REGISTRY + "/").removesuffix("/latest")
            return b'{"dist": {"tarball": "%s/%s/-/x.tgz"}}' % (fonts.REGISTRY.encode(), package.encode())
        package = url.removeprefix(fonts.REGISTRY + "/").split("/-/")[0]
        fid = package.split("/")[1]
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as tar:
            for subset in ("latin", "latin-ext"):
                for part in ("wght", "400", "600", "700"):
                    for style in ("normal", "italic"):
                        name = f"{fid}-{subset}-{part}-{style}.woff2"
                        data = self.font(name)
                        info = tarfile.TarInfo(f"package/files/{name}")
                        info.size = len(data)
                        tar.addfile(info, io.BytesIO(data))
        return out.getvalue()


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch) -> FakeNet:
    fake = FakeNet()
    monkeypatch.setattr(fonts, "_get", fake)
    return fake


def test_the_catalogue_has_the_google_fonts() -> None:
    every = webfonts.catalogue()
    assert len(every) > 1800
    lora = webfonts.find("lora")
    assert lora is not None and lora["kind"] == "serif" and lora["variable"] == "400 700" and lora["italic"]
    assert webfonts.kind("JetBrains Mono") == "mono" and webfonts.kind("Our Own Font") is None
    assert webfonts.unicode_range(lora, "latin").startswith("U+0000-00FF")


def test_the_fallback_follows_the_kind_of_font() -> None:
    css = theme_css({"fonts": {"heading": "Lora", "body": "JetBrains Mono"}})
    assert '--ps-font-heading: "Lora", "Iowan Old Style"' in css
    assert '--ps-font-body: "JetBrains Mono", ui-monospace' in css


def test_a_variable_google_font_is_four_files(settings: Settings, site_id: str, net: FakeNet) -> None:
    files = fonts.add_google(settings, site_id, "Lora")
    assert [(f["file"], f["weight"], f["style"], f["subset"]) for f in files] == [
        ("assets/fonts/lora-latin-wght-normal.woff2", "400 700", "normal", "latin"),
        ("assets/fonts/lora-latin-ext-wght-normal.woff2", "400 700", "normal", "latin-ext"),
        ("assets/fonts/lora-latin-wght-italic.woff2", "400 700", "italic", "latin"),
        ("assets/fonts/lora-latin-ext-wght-italic.woff2", "400 700", "italic", "latin-ext"),
    ]
    assert all(f["source"] == "google" and f["range"].startswith("U+") for f in files)
    assert (settings.sites_dir / site_id / "assets/fonts/lora-latin-wght-normal.woff2").read_bytes().startswith(b"wOF2")
    asked = len(net.asked)
    fonts.add_google(settings, site_id, "Lora")
    assert len(net.asked) == asked  # kept in the cache: downloaded once


def test_a_static_font_gets_regular_semibold_bold_and_italic(settings: Settings, site_id: str, net: FakeNet) -> None:
    files = fonts.add_google(settings, site_id, "Libre Baskerville")
    font = webfonts.find("Libre Baskerville")
    assert font is not None and not font["variable"]
    weights = sorted({(f["weight"], f["style"]) for f in files})
    expected = sorted({(str(w), "normal") for w in font["weights"] if w in (400, 600, 700)} | {("400", "italic")})
    assert weights == expected


def test_the_registry_when_the_cdn_cant_be_reached(
    settings: Settings, site_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeNet(cdn=False)
    monkeypatch.setattr(fonts, "_get", fake)
    files = fonts.add_google(settings, site_id, "Lora")
    assert len(files) == 4
    assert sum(u.startswith(fonts.CDN) for u in fake.asked) == 1  # one try, then the registry for all
    assert (settings.sites_dir / site_id / "assets/fonts/lora-latin-ext-wght-italic.woff2").is_file()


def test_choosing_fonts_on_the_brand_screen(client: TestClient, settings: Settings, site_id: str, net: FakeNet) -> None:
    api = f"/api/v1/sites/{site_id}"
    theme = client.get(f"{api}/theme").json()["theme"]
    before = list(theme["fontFiles"])
    # The picker downloads a font as it's chosen, for the preview; saving keeps it.
    got = client.post(f"{api}/fonts", json={"family": "Lora"}).json()["files"]
    theme["fonts"]["heading"] = "Lora"
    theme["fontFiles"] = before + got
    saved = client.put(f"{api}/theme", json={"value": theme}).json()["theme"]
    assert [f["family"] for f in saved["fontFiles"]].count("Lora") == 4
    css = theme_css(saved)
    assert "unicode-range: U+0100-02BA" in css and "lora-latin-ext-wght-normal.woff2" in css
    assert 'href="assets/fonts/lora-latin-wght-normal.woff2"' in font_preloads(saved)
    assert "latin-ext" not in font_preloads(saved)  # only the Latin file is fetched up front

    # Chosen by name only (a preset, or the API): saving downloads it.
    saved["fonts"]["heading"] = "Merriweather"
    saved = client.put(f"{api}/theme", json={"value": saved}).json()["theme"]
    families = {f["family"] for f in saved["fontFiles"]}
    assert "Merriweather" in families and "Lora" not in families  # Lora's no longer used
    folder = settings.sites_dir / site_id / "assets" / "fonts"
    assert not list(folder.glob("lora-*")) and list(folder.glob("merriweather-*"))
    assert all(f["file"] in {x["file"] for x in saved["fontFiles"]} for f in before)  # the template's stay

    # Publishing sends the brand's fonts and no others.
    (folder / "stray-latin-400-normal.woff2").write_bytes(b"wOF2")
    assert client.post(f"{api}/publish").status_code == 200
    public = settings.sites_dir / site_id / "public" / "assets" / "fonts"
    assert list(public.glob("merriweather-*")) and not (public / "stray-latin-400-normal.woff2").exists()


def test_fonts_chosen_before_stay_as_they_were(client: TestClient, site_id: str, net: FakeNet) -> None:
    api = f"/api/v1/sites/{site_id}"
    theme = client.get(f"{api}/theme").json()["theme"]
    client.put(f"{api}/theme", json={"value": {**theme, "radius": "6px"}})
    assert net.asked == []  # nothing newly chosen, nothing downloaded


def test_a_font_that_cant_be_downloaded_still_saves(
    client: TestClient, site_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def offline(url: str, limit: int) -> bytes:
        raise OSError("offline")

    monkeypatch.setattr(fonts, "_get", offline)
    api = f"/api/v1/sites/{site_id}"
    theme = client.get(f"{api}/theme").json()["theme"]
    theme["fonts"]["body"] = "Lora"
    answer = client.put(f"{api}/theme", json={"value": theme}).json()
    assert answer["theme"]["fonts"]["body"] == "Lora" and "couldn't be downloaded" in answer["warnings"][0]
    assert client.post(f"{api}/fonts", json={"family": "Lora"}).status_code == 422
    assert client.post(f"{api}/fonts", json={"family": "Not A Google Font"}).status_code == 422


def test_uploading_the_brands_own_font(client: TestClient, settings: Settings, site_id: str) -> None:
    from fontTools.ttLib import TTFont  # type: ignore[import-untyped]

    api = f"/api/v1/sites/{site_id}"
    # A TTF is converted to WOFF2; the family, weights and style come from the font itself.
    font = TTFont(str(STARTER_FONT))
    font.flavor = None
    ttf = io.BytesIO()
    font.save(ttf)
    reply = client.post(f"{api}/fonts/upload", files={"file": ("DMSans.ttf", ttf.getvalue(), "font/ttf")})
    assert reply.status_code == 200, reply.text
    entry = reply.json()["file"]
    assert entry == {"family": "DM Sans", "file": "assets/fonts/dm-sans-100-1000-normal.woff2",
                     "weight": "100 1000", "style": "normal", "source": "upload"}  # fmt: skip
    stored = settings.sites_dir / site_id / entry["file"]
    assert stored.read_bytes()[:4] == b"wOF2"

    bad = client.post(f"{api}/fonts/upload", files={"file": ("x.ttf", b"\0\1\0\0 not really", "font/ttf")})
    assert bad.status_code == 422 and "isn't a font" in bad.json()["detail"]
    wrong = client.post(f"{api}/fonts/upload", files={"file": ("x.svg", b"<svg/>", "image/svg+xml")})
    assert wrong.status_code == 422

    # Kept while the brand lists it; removed from the brand, the file goes too.
    theme = client.get(f"{api}/theme").json()["theme"]
    theme["fontFiles"].append(entry)
    theme["fonts"]["heading"] = "DM Sans"
    saved = client.put(f"{api}/theme", json={"value": theme}).json()["theme"]
    assert entry in saved["fontFiles"] and stored.is_file()
    saved["fontFiles"].remove(entry)
    client.put(f"{api}/theme", json={"value": saved})
    assert not stored.exists()


def test_only_managers_add_fonts(client: TestClient, settings: Settings, site_id: str) -> None:
    sign_in_as(client, settings, "editor", site_id)
    api = f"/api/v1/sites/{site_id}"
    assert client.post(f"{api}/fonts", json={"family": "Lora"}).status_code == 403
    assert client.post(f"{api}/fonts/upload", files={"file": ("a.woff2", b"wOF2", "font/woff2")}).status_code == 403


def test_the_picker_shows_fonts_from_this_install(client: TestClient, net: FakeNet) -> None:
    listed = client.get("/api/v1/fonts", headers={"Accept-Encoding": "gzip"})
    assert listed.headers["content-encoding"] == "gzip"
    every = listed.json()["fonts"]
    assert len(every) > 1800 and {"id", "family", "kind", "weights", "italic", "variable", "licence"} <= set(every[0])
    sample = client.get("/api/v1/fonts/lora/sample.woff2")
    assert sample.status_code == 200 and sample.content.startswith(b"wOF2")
    assert sample.headers["content-type"] == "font/woff2"
    assert client.get("/api/v1/fonts/no-such-font/sample.woff2").status_code == 404
