#!/usr/bin/env python3
"""Builds a Product site template.json from content: the pages, sections and collections a
software product's site needs. The Product site starter is built from LUMEN below:

    python3 scripts/product_site.py            rewrites starter-templates/product-site/template.json

Another product's site (astrologystudio.online, say) imports `build` and gives its own content,
so its pages keep the same structure as the starter.

Pages: Home, Features, Get started, Self-host, Guides, Blog, Releases, About, Contact, Privacy and
Terms. Guides, Blog and Releases are collections, each with an index page and an item page.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

SCHEMA = [
    {"key": "appUrl", "type": "link", "label": "The app's address", "multiline": False},
    {"key": "signupPath", "type": "text", "label": "Sign-up path in the app", "multiline": False},
    {"key": "loginPath", "type": "text", "label": "Log-in path in the app", "multiline": False},
    {"key": "hostedLimit", "type": "number", "label": "Hosted daily limit", "multiline": False},
    {"key": "installerCommand", "type": "text", "label": "Installer command", "multiline": False},
    {"key": "footerText", "type": "text", "label": "Footer text", "multiline": True},
    {"key": "copyright", "type": "text", "label": "Copyright holder", "multiline": False},
]

SIGNUP = "{{globals.appUrl}}{{globals.signupPath}}"
LOGIN = "{{globals.appUrl}}{{globals.loginPath}}"

# The fields of the app's own presets, so these collections behave like ones made in the app.
sys.path.insert(0, str(ROOT / "server"))
from publishstudio.collections import PRESETS  # noqa: E402

BLOG_FIELDS = PRESETS["blog"]["fields"]
GUIDE_FIELDS = PRESETS["guides"]["fields"]
RELEASE_FIELDS = PRESETS["releases"]["fields"]


def _frame(c: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    top = [{"component": "core/nav", "values": {"sticky": True}}]
    bottom = [
        {
            "component": "core/footer",
            "values": {
                "text": "{{globals.footerText}}",
                "links": [{"label": label, "link": link} for label, link in c["footer"]],
            },
        }
    ]
    return top, bottom


def _header(heading: str, text: str = "", eyebrow: str = "") -> dict[str, Any]:
    return {"component": "core/page-header", "values": {"eyebrow": eyebrow, "heading": heading, "text": text}}


def _text(body: str, heading: str = "", width: str = "narrow") -> dict[str, Any]:
    return {"component": "core/text", "values": {"heading": heading, "body": body, "width": width}}


def build(c: dict[str, Any]) -> dict[str, Any]:
    top, bottom = _frame(c)

    def page(pid: str, slug: str, title: str, sections: list[dict[str, Any]], description: str = "",
             template: bool = False) -> dict[str, Any]:  # fmt: skip
        out: dict[str, Any] = {"id": pid, "slug": slug, "title": title, "seo": {"description": description},
                               "sections": [*top, *sections, *bottom]}  # fmt: skip
        if template:
            out["template"] = True
        return out

    home = c["home"]
    features = c["features"]
    start = c["getStarted"]
    selfhost = c["selfHost"]
    pages = [
        page("home", "/", c["name"], [
            {"component": "core/hero", "variant": "image-right", "values": {
                "eyebrow": home["eyebrow"], "heading": home["heading"], "text": home["text"],
                "image": "assets/hero.webp", "imageAlt": home["imageAlt"], "note": home["note"],
                "buttons": [{"label": "Start free", "link": SIGNUP, "style": "primary"},
                            {"label": "See the features", "link": "/features", "style": "secondary"}]}},
            {"component": "core/cards-grid", "values": {
                "eyebrow": "", "heading": home["cardsHeading"], "intro": home["cardsIntro"],
                "cards": [{"icon": i, "title": t, "text": x, "link": ""} for i, t, x in home["cards"]]}},
            {"component": "core/feature-list", "values": {
                "eyebrow": "", "heading": home["highlightsHeading"], "intro": home["highlightsIntro"],
                "items": [{"icon": i, "title": t, "text": x} for i, t, x in home["highlights"]]}},
            {"component": "core/plan-cards", "values": {
                "heading": home["optionsHeading"], "intro": home["optionsIntro"],
                "plans": [
                    {"name": start["hosted"]["name"], "summary": start["hosted"]["text"], "featured": True,
                     "points": [{"text": p} for p in start["hosted"]["points"][:2]], "button": "Start free", "link": SIGNUP},
                    {"name": start["self"]["name"], "summary": start["self"]["text"], "featured": False,
                     "points": [{"text": p} for p in start["self"]["points"][:2]], "button": start["self"]["button"],
                     "link": "/self-host"},
                ], "note": ""}},
            {"component": "core/cta", "values": {
                "heading": home["ctaHeading"], "text": home["ctaText"],
                "buttons": [{"label": "Start free", "link": SIGNUP, "style": "primary"}]}},
        ], c["description"]),  # fmt: skip
        page("features", "/features", "Features", [
            _header("Features", features["intro"]),
            *[{"component": "core/image-text", "values": {
                "eyebrow": f[0], "heading": f[1], "body": f[2], "image": "assets/studio.webp", "imageAlt": "",
                "side": "right" if n % 2 else "left", "linkLabel": "", "link": ""}}
              for n, f in enumerate(features["items"])],
            {"component": "core/cta", "values": {
                "heading": home["ctaHeading"], "text": home["ctaText"],
                "buttons": [{"label": "Start free", "link": SIGNUP, "style": "primary"}]}},
        ], features["description"]),  # fmt: skip
        page("get-started", "/get-started", "Get started", [
            _header("Get started", start["intro"]),
            {"component": "core/plan-cards", "values": {"heading": "", "intro": "", "note": start.get("note", ""), "plans": [
                {"name": start["hosted"]["name"], "price": "Free", "summary": start["hosted"]["text"], "featured": True,
                 "points": [{"text": p} for p in start["hosted"]["points"]], "button": "Start free", "link": SIGNUP},
                {"name": start["self"]["name"], "price": "Free", "summary": start["self"]["text"], "featured": False,
                 "points": [{"text": p} for p in start["self"]["points"]], "button": start["self"]["button"],
                 "link": "/self-host"},
            ]}},
            {"component": "core/faq", "values": {
                "heading": "Questions", "items": [{"question": q, "answer": a} for q, a in start["faq"]]}},
        ], start["description"]),  # fmt: skip
        page("self-host", "/self-host", "Self-host", [
            _header("Self-host", selfhost["intro"]),
            _text(selfhost["need"], "What you need"),
            {"component": "core/code", "values": {
                "heading": "Install it", "intro": selfhost["installIntro"], "code": "{{globals.installerCommand}}",
                "button": "Copy", "note": selfhost["installNote"]}},
            _text(selfhost["does"], "What the installer does"),
            _text(selfhost["after"], "After installing"),
        ], selfhost["description"]),  # fmt: skip
        page("guides", "/guides", "Guides", [
            _header("Guides", c["guides"]["intro"]),
            {"component": "core/download-list", "values": {"heading": "", "collection": "guides", "category": "", "limit": 0}},
        ], c["guides"]["intro"]),  # fmt: skip
        page("guides-item", "/guides/item-template", "Guides: each guide", [
            {"component": "core/article", "values": {"showCover": True, "showTags": False, "backLabel": "All guides"}},
        ], template=True),
        page("blog", "/blog", "Blog", [
            _header("Blog", c["blog"]["intro"]),
            {"component": "core/collection-list", "variant": "grid", "values": {
                "heading": "", "collection": "blog", "limit": 0, "category": "", "tag": "", "showSummary": True,
                "moreLabel": ""}},
        ], c["blog"]["intro"]),  # fmt: skip
        page("blog-item", "/blog/item-template", "Blog: each post", [
            {"component": "core/article", "values": {"showCover": True, "showTags": True, "backLabel": "All posts"}},
        ], template=True),
        page("releases", "/releases", "Releases", [
            _header("Releases", c["releases"]["intro"]),
            {"component": "core/collection-list", "variant": "timeline", "values": {
                "heading": "", "collection": "releases", "limit": 0, "category": "", "tag": "", "showSummary": True,
                "moreLabel": ""}},
        ], c["releases"]["intro"]),  # fmt: skip
        page("releases-item", "/releases/item-template", "Releases: each release", [
            {"component": "core/article", "values": {"showCover": False, "showTags": False, "backLabel": "All releases"}},
        ], template=True),
        page("about", "/about", "About", [_header("About", c["about"]["intro"]), _text(c["about"]["body"])]),
        page("contact", "/contact", "Contact", [
            _header("Contact", c["contact"]["intro"]),
            {"component": "studio/form", "values": {"heading": "", "intro": "", "width": "narrow", "height": 640}},
            _text(c["contact"]["body"]),
        ]),  # fmt: skip
        page("privacy", "/privacy", "Privacy", [_header("Privacy", c["privacy"]["intro"]), _text(c["privacy"]["body"])]),
        page("terms", "/terms", "Terms", [_header("Terms", c["terms"]["intro"]), _text(c["terms"]["body"])]),
    ]
    collections = [
        {"id": "guides", "name": "Guides", "preset": "guides", "path": "/guides", "sort": "title", "feed": False,
         "fields": GUIDE_FIELDS, "indexPage": "guides", "itemPage": "guides-item", "items": c["guides"].get("items", [])},
        {"id": "blog", "name": "Blog", "preset": "blog", "path": "/blog", "sort": "-date", "feed": True,
         "fields": BLOG_FIELDS, "indexPage": "blog", "itemPage": "blog-item", "items": c["blog"].get("items", [])},
        {"id": "releases", "name": "Releases", "preset": "releases", "path": "/releases", "sort": "-date", "feed": True,
         "fields": RELEASE_FIELDS, "indexPage": "releases", "itemPage": "releases-item",
         "items": c["releases"].get("items", [])},
    ]  # fmt: skip
    used = sorted({s["component"] for p in pages for s in p["sections"]})
    return {
        "format": "studiosite/1",
        "id": c["id"],
        "name": c["templateName"],
        "version": c["version"],
        "author": c["author"],
        "license": c.get("license", "MIT"),
        "description": c["templateDescription"],
        "screenshot": "screenshot.webp",
        "tags": c.get("tags", []),
        "requiresPublishStudio": ">=0.9.0",
        "theme": c["theme"],
        "requires": [f"{cid}@^1" for cid in used],
        "globals": {
            "siteName": c["name"],
            "description": c["description"],
            "nav": [
                {"label": "Features", "page": "features"},
                {"label": "Get started", "page": "get-started"},
                {"label": "Guides", "page": "guides"},
                {"label": "Blog", "page": "blog"},
                {"label": "Log in", "link": LOGIN},
                {"label": "Start free", "link": SIGNUP, "style": "button"},
            ],
            **c["values"],
        },
        "globalsSchema": SCHEMA,
        "pages": pages,
        "collections": collections,
    }


FOOTER = [("Self-host", "/self-host"), ("Releases", "/releases"), ("About", "/about"), ("Contact", "/contact"),
          ("Privacy", "/privacy"), ("Terms", "/terms")]  # fmt: skip

LUMEN: dict[str, Any] = {
    "id": "org.studioapps.templates.product-site",
    "templateName": "Product site",
    "version": "0.3.0",
    "author": {"name": "Studio Apps", "url": "https://getstudioapps.com"},
    "templateDescription": (
        "A calm site for a software product: home, features, plans, self-hosting with a copyable installer, "
        "guides to download, a blog, release notes, contact and the legal pages."
    ),
    "tags": ["product", "software", "blog", "downloads"],
    "theme": {
        "colors": {
            "light": {"bg": "#F4EFE6", "text": "#1E2430", "accent": "#A34D26", "muted": "#5F6673"},
            "dark": {"bg": "#141B2D", "text": "#E8E6E1", "accent": "#E08A5F", "muted": "#A3ABBA"},
        },
        "fonts": {"heading": "Gelasio", "body": "DM Sans"},
        "radius": "14px",
        "maxWidth": "1160px",
        "spacing": "comfortable",
        "fontFiles": [
            {"family": "Gelasio", "file": "assets/fonts/gelasio.woff2", "weight": "400 700", "style": "normal"},
            {"family": "DM Sans", "file": "assets/fonts/dm-sans.woff2", "weight": "100 1000", "style": "normal"},
        ],
    },
    "name": "Lumen",
    "description": "Lumen is a calm, capable app for people who like their tools quiet.",
    "values": {
        "appUrl": "https://app.lumen.example",
        "signupPath": "/signup",
        "loginPath": "/login",
        "hostedLimit": 200,
        "installerCommand": "curl -fsSL https://lumen.example/install | sudo bash",
        "footerText": "Lumen: everything you need and nothing you don't. Free, hosted or on your own server.",
        "copyright": "Lumen",
    },
    "footer": FOOTER,
    "home": {
        "eyebrow": "Now in early access",
        "heading": "Do the work. Skip the clutter.",
        "text": "Lumen keeps everything you need one click away and nothing you don't in the way.",
        "imageAlt": "The Lumen app showing a chart and its settings",
        "note": "Free. Hosted with up to {{globals.hostedLimit}} projects, or on your own server with no limit.",
        "cardsHeading": "Built to stay out of your way",
        "cardsIntro": "Three ideas shape everything in the app.",
        "cards": [
            ("◐", "Everything visible", "One toolbar across the top. No menus inside menus, no settings you can't find."),
            ("◇", "Yours to keep", "Your data lives in one file you can back up, move or take with you."),
            ("○", "Light or dark", "Easy on the eyes in either mode, and it follows your computer's setting."),
        ],
        "highlightsHeading": "Made for the work, not the menus",
        "highlightsIntro": "What people use every day, and nothing they don't.",
        "highlights": [
            ("◎", "The work comes first", "Your project fills the screen; the tools sit in one panel."),
            ("⚹", "Your view", "Switch off what you never use and the menus get shorter."),
            ("▦", "Reports beside the work", "Reports open in tabs, without leaving what you're doing."),
            ("✧", "Quick everywhere", "Fast on a phone, a laptop or a big screen."),
        ],
        "optionsHeading": "Free either way",
        "optionsIntro": "Sign up and start straight away, or install Lumen on a server of your own.",
        "ctaHeading": "Try Lumen today",
        "ctaText": "All you need is an email address.",
    },
    "features": {
        "intro": "Everything people use day to day, laid out so the work stays in front of you.",
        "description": "Lumen's features: a clear workspace, your own view, reports in tabs, light and dark.",
        "items": [
            ("Workspace", "A workspace that fills the screen",
             "Your project takes most of the window, with everything else in one panel on the left."),
            ("Your view", "Only what you use",
             "Choose the features you want and switch off the rest.\n\n- Shorter menus\n- Your own colours\n- Saved per project"),
            ("Themes", "Light, dark and your own colours", "Light and dark modes, and themes of your own."),
        ],
    },
    "getStarted": {
        "intro": "Lumen is free. Use it here, or run it on a server of your own.",
        "description": "Use Lumen free, hosted or on your own server.",
        "hosted": {"name": "Hosted", "text": "Sign up with an email address and start straight away. Nothing to install.",
                   "points": ["Up to {{globals.hostedLimit}} projects", "Every feature included", "Export or delete your account at any time"]},
        "self": {"name": "Self-hosted", "text": "Install Lumen on a server you rent, for yourself or your team.",
                 "points": ["No limits", "One command installs it, certificates included", "Updates when you choose"],
                 "button": "How to self-host"},
        "faq": [
            ("Will hosted always be free?", "Hosted is free. If that ever changes you'll hear about it well in advance, and you can move to a self-hosted install."),
            ("Do I need to know about servers to self-host?", "A little. You need a small Linux server and a domain name. The installer does the rest."),
        ],
    },  # fmt: skip
    "selfHost": {
        "intro": "Run Lumen on your own server. One command installs it.",
        "description": "Install Lumen on your own Linux server with one command.",
        "need": "- A small Linux server (Ubuntu or Debian) from any provider\n- A domain or subdomain pointed at that server\n- About ten minutes",
        "installIntro": "Sign in to your server and run:",
        "installNote": "It asks for your address, then does the rest.",
        "does": "- Installs Docker if the server doesn't have it\n- Sets up a web server that gets and renews HTTPS certificates\n- Installs Lumen and starts it\n- Leaves a single `lumen` command for updates, backups and logs",
        "after": "Open your address in a browser and create the owner's login.\n\nThe self-hosting guide on the [Guides](/guides) page goes through each step.",
    },  # fmt: skip
    "guides": {"intro": "Step-by-step guides to download, from your first project to running your own server."},
    "blog": {"intro": "News, articles and how-tos from Lumen."},
    "releases": {"intro": "What changed in each version of Lumen."},
    "about": {"intro": "Lumen is made for people who like their tools quiet.",
              "body": "Lumen does what most people need and leaves out what they don't.\n\nIt's made by a small team."},
    "contact": {"intro": "Questions, suggestions or something not working? Send a message and you'll get a reply by email.",
                "body": ""},
    "privacy": {"intro": "Draft: replace before launch.",
                "body": "**This is placeholder text.** Write the real privacy notice before sign-ups open.\n\n## This website\n\nSay how visits are counted, if at all.\n\n## The app\n\nDescribe what the app keeps, why, where, for how long, and how to export or delete it."},
    "terms": {"intro": "Draft: replace before launch.",
              "body": "**This is placeholder text.** Write the terms for the hosted service before sign-ups open."},
}  # fmt: skip


def main() -> int:
    target = ROOT / "starter-templates" / "product-site" / "template.json"
    target.write_text(json.dumps(build(LUMEN), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
