"""The quality bar, checked: publish the sample site and test the result.

    python quality/check_site.py                     (after `npm ci` in quality/ and `pip install -e server[dev]`)
    python quality/check_site.py --template X.zip    the same checks on a site made from another template

1. Starts Pages on a throwaway data folder, sets up the sample site with a blog post and a
   guide, and publishes it.
2. Serves the published files the way a plain web server would.
3. Runs Lighthouse on each page (mobile and desktop): performance, accessibility, best practices and
   SEO must each score at least 95.
4. Runs axe on each page in light and dark mode: no accessibility violations (contrast included).

Reports go to quality/reports/. Exits non-zero if anything falls short.
"""

from __future__ import annotations

import functools
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPORTS = HERE / "reports"
THRESHOLD = 0.95
CATEGORIES = ("performance", "accessibility", "best-practices", "seo")


def chrome() -> str:
    for candidate in (
        os.environ.get("CHROME_PATH"),
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ):
        if candidate and Path(candidate).exists():
            return candidate
    sys.exit("Chrome not found: set CHROME_PATH.")


def build_sample(data_dir: Path, template_zip: Path | None = None) -> Path:
    """The sample site with a post and a guide, published (or, given a template zip, a site made
    from it with the same post and guide added). Returns its public/ folder."""
    sys.path.insert(0, str(ROOT / "server"))
    from fastapi.testclient import TestClient
    from pypdf import PdfWriter

    from studioapps.pages.app import create_app
    from studioapps.pages.config import Settings

    settings = Settings(data_dir=data_dir)
    with TestClient(create_app(settings)) as client:
        r = client.post(
            "/api/v1/auth/setup",
            json={
                "email": "check@example.com",
                "name": "Check",
                "password": "quality check pw",
            },
        )
        client.headers["X-CSRF-Token"] = r.json()["csrf"]
        site = client.get("/api/v1/sites").json()[0]["id"]
        if template_zip is not None:
            up = client.post(
                "/api/v1/templates/upload",
                files={
                    "file": (
                        template_zip.name,
                        template_zip.read_bytes(),
                        "application/zip",
                    )
                },
            )
            assert up.status_code == 201, up.text
            print("Template report:", json.dumps(up.json()["report"]))
            site = client.post(
                "/api/v1/sites", json={"template": up.json()["template"]["id"]}
            ).json()["id"]
        api = f"/api/v1/sites/{site}"
        client.put(
            f"{api}/publishing",
            json={
                "value": {
                    "url": "https://lumen.example",
                    "shareImage": "assets/hero.webp",
                }
            },
        )
        post = client.post(f"{api}/collections/blog/items", json={"values": {
            "title": "Why we built Lumen", "summary": "A short story about quiet software.", "category": "News",
            "tags": "lumen, design", "cover": "assets/studio.webp", "coverAlt": "Soft shapes in warm colours",
            "body": "## The idea\n\nWe wanted software that **stays out of the way**.\n\n- One toolbar\n- Light and dark",
        }}).json()  # fmt: skip
        client.patch(
            f"{api}/items/{post['id']}",
            json={"status": "published", "published_at": "2026-11-01"},
        )
        writer = PdfWriter()
        writer.add_blank_page(width=595, height=842)
        buf = io.BytesIO()
        writer.write(buf)
        pdf = client.post(
            f"{api}/media", files={"file": ("Getting started.pdf", buf.getvalue())}
        ).json()
        guide = client.post(f"{api}/collections/guides/items", json={"values": {
            "title": "Getting started", "summary": "Everything to begin with.", "category": "Basics", "file": pdf["path"],
        }}).json()  # fmt: skip
        client.patch(
            f"{api}/items/{guide['id']}",
            json={"status": "published", "published_at": "2026-11-01"},
        )
        # The home page designed visually (0.10): its starting design, as the visual editor saves it.
        home = next(p for p in client.get(f"{api}/pages").json() if p["slug"] == "/")
        seed = client.get(f"{api}/pages/{home['id']}/design").json()
        r = client.put(
            f"{api}/pages/{home['id']}/design",
            json={"project": {}, "html": seed["html"], "css": ""},
        )
        assert r.status_code == 200, r.text
        # A newsletter signup on the About page (Campaign answers as it does today).
        from studioapps.pages import integrations

        integrations.fetch = lambda url, key: (
            200,
            {"name": "Website", "account_id": "acc_1"},
        )
        client.put(
            f"{api}/integrations/campaign",
            json={"url": "https://mail.lumen.example", "key": "k"},
        )
        signup = client.post(
            f"{api}/pages/about/sections",
            json={"component": "studio/signup", "position": 3},
        ).json()
        client.patch(
            f"{api}/sections/{signup['id']}",
            json={"values": {"list": {"id": "lst_1", "name": "News"}, "askName": True}},
        )
        report = client.post(f"{api}/publish").json()
        print(f"Published {report['pages']} pages and {report['items']} items.")
    return data_dir / "sites" / site / "public"


class Handler(http.server.SimpleHTTPRequestHandler):
    """A plain static server, with 404.html for missing addresses (like Caddy's file_server)."""

    def send_error(
        self, code: int, message: str | None = None, explain: str | None = None
    ) -> None:
        page = Path(self.directory) / "404.html"
        if code == 404 and page.is_file():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().send_error(code, message, explain)

    def log_message(self, *args: object) -> None:
        pass


def serve(folder: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(folder))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


_PLAIN_FONTS = ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation")


def plain_fonts() -> dict[str, str]:
    """Chrome's environment with only the plain fonts a fresh Linux server or a CI runner has.
    A designer's machine often has fonts like the site's own, or ones matching its fallbacks
    (Gelasio for Georgia, say), which hide text moving when the site's fonts arrive."""
    dirs = [d for d in _PLAIN_FONTS if Path(d).is_dir()]
    if not dirs:
        return {}
    conf = REPORTS / "fonts.conf"
    conf.write_text(
        '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n<fontconfig>\n'
        + "".join(f"  <dir>{d}</dir>\n" for d in dirs)
        + f"  <cachedir>{REPORTS / 'fontcache'}</cachedir>\n</fontconfig>\n"
    )
    return {"FONTCONFIG_FILE": str(conf)}


def lighthouse(url: str, name: str, desktop: bool) -> dict[str, float]:
    out = REPORTS / f"lighthouse-{name}-{'desktop' if desktop else 'mobile'}.json"
    command = [
        "npx", "--no-install", "lighthouse", url, "--quiet", "--output=json", f"--output-path={out}",
        f"--only-categories={','.join(CATEGORIES)}", f"--chrome-path={chrome()}",
        "--chrome-flags=--headless=new --no-sandbox --disable-gpu",
        *(["--preset=desktop"] if desktop else []),
    ]  # fmt: skip
    subprocess.run(
        command, cwd=HERE, check=True, env={**os.environ, "CHROME_PATH": chrome(), **plain_fonts()}
    )
    result = json.loads(out.read_text())
    scores = {c: result["categories"][c]["score"] or 0.0 for c in CATEGORIES}
    audits = result.get("audits", {})
    scores["_why"] = ", ".join(  # type: ignore[assignment]
        f"{label} {audits[key].get('displayValue', '?')}".replace("\xa0", " ")
        for key, label in (("largest-contentful-paint", "LCP"), ("total-blocking-time", "TBT"),
                           ("cumulative-layout-shift", "CLS"))
        if key in audits
    )  # fmt: skip
    return scores


PERFORMANCE_TRIES = 3
"""Lighthouse's performance score varies from run to run, most on busy shared machines (CI runners):
a page below the bar is measured again, up to this many times in all, and its best run counts.
Accessibility, best practices and SEO don't vary, so they're measured once."""


def measured(url: str, name: str, desktop: bool) -> tuple[dict[str, float], int]:
    best = lighthouse(url, name, desktop)
    tries = 1
    while best["performance"] < THRESHOLD and tries < PERFORMANCE_TRIES:
        again = lighthouse(url, name, desktop)
        tries += 1
        if again["performance"] > best["performance"]:
            best = again
    return best, tries


def axe(base: str, paths: list[str]) -> list[str]:
    from playwright.sync_api import sync_playwright

    script = (HERE / "node_modules" / "axe-core" / "axe.min.js").read_text()
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome(), args=["--no-sandbox"])
        for scheme in ("light", "dark"):
            for width in (1280, 390):
                page = browser.new_page(
                    viewport={"width": width, "height": 900}, color_scheme=scheme
                )
                for path in paths:
                    page.goto(base + path, wait_until="networkidle")
                    page.add_script_tag(content=script)
                    result = page.evaluate(
                        "() => axe.run(document, {resultTypes: ['violations']})"
                    )
                    for v in result["violations"]:
                        targets = ", ".join(str(n["target"]) for n in v["nodes"][:3])
                        problems.append(
                            f"{path} ({scheme}, {width}px): {v['id']}: {v['help']} [{targets}]"
                        )
                page.close()
        browser.close()
    return problems


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    template = (
        Path(sys.argv[sys.argv.index("--template") + 1]).resolve()
        if "--template" in sys.argv
        else None
    )
    data = Path(tempfile.mkdtemp(prefix="ps-quality-"))
    try:
        public = build_sample(data, template)
        server, base = serve(public)
        paths = [
            "/",
            "/features/",
            "/get-started/",
            "/self-host/",
            "/blog/",
            "/blog/why-we-built-lumen/",
            "/guides/",
            "/releases/",
            "/about/",
            "/contact/",
            "/nope/",
        ]
        failures = []
        print("\nLighthouse (minimum 95):")
        for path in paths[:-1]:
            name = path.strip("/").replace("/", "-") or "home"
            for desktop in (False, True):
                scores, tries = measured(base + path, name, desktop)
                why = str(scores.pop("_why", ""))
                line = "  ".join(f"{c} {round(s * 100)}" for c, s in scores.items())
                low = any(s < THRESHOLD for s in scores.values())
                note = (f"  (best of {tries})" if tries > 1 else "") + (
                    f"  [{why}]" if low else ""
                )
                print(
                    f"  {'LOW' if low else 'ok '} {path:<28} {'desktop' if desktop else 'mobile ':<8} {line}{note}"
                )
                failures += [f"{path} {'desktop' if desktop else 'mobile'} {c} {round(s * 100)}"
                             for c, s in scores.items() if s < THRESHOLD]  # fmt: skip
        print("\naxe (light and dark, wide and narrow):")
        problems = axe(base, paths)
        print(
            "  ok  no violations"
            if not problems
            else "\n".join(f"  {p}" for p in problems)
        )
        server.shutdown()
        if failures or problems:
            print("\nBelow the bar:\n  " + "\n  ".join(failures + problems))
            return 1
        print("\nEverything meets the bar.")
        return 0
    finally:
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
