#!/usr/bin/env python3
"""Builds the Sharp starter template (starter-templates/sharp/template.json).

    python3 scripts/sharp_site.py

A dark, confident product site: a lime accent, a gradient on the hero's first words, big
Titillium headings, outlined cards with plain icons, and a three-column footer with the menu,
contacts and social links, with a Campaign newsletter band above it. Light mode is a pale olive version.

Pages: Home, Features, Pricing and Contact. The nav, hero, statement, callout and footer are the
template's own sections (sharp/…); everything else is a core section, so it follows the brand.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "starter-templates" / "sharp"

# ---------------------------------------------------------------- the template's own sections

NAV = {
    "id": "sharp/nav",
    "version": "1.0.0",
    "name": "Sharp navigation",
    "category": "Headers",
    "icon": "menu",
    "placement": "header",
    "fields": [
        {
            "key": "mark",
            "type": "image",
            "label": "Mark beside the name",
            "help": "A small square picture; not shown when the brand has a logo",
        },
        {"key": "sticky", "type": "toggle", "label": "Stay at the top when scrolling", "default": True},
    ],
    "html": (
        '<header class="sn{{#if sticky}} sn--sticky{{/if}}">\n'
        '  <div class="ps-container sn__inner">\n'
        '    <a class="sn__brand" href="{{home}}">{{#if brand.logo}}{{> logo}}{{else}}'
        '{{#if mark}}<img class="sn__mark" src="{{mark}}" alt="" width="22" height="22">{{/if}}'
        '<span class="sn__name">{{site.name}}</span>{{/if}}</a>\n'
        '    <nav class="sn__links" aria-label="Main">{{> menu}}{{> mode}}</nav>\n'
        "  </div>\n"
        "</header>"
    ),
    "css": "\n".join(
        [
            "& .sn { background: color-mix(in oklab, var(--ps-bg) 90%, transparent); }",
            "& .sn--sticky { position: sticky; top: 0; z-index: 5; backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); }",
            "& .sn__inner { display: flex; align-items: center; justify-content: space-between; gap: var(--ps-space-s); min-height: 4.5rem; flex-wrap: wrap; padding-block: 0.5rem; }",
            "& .sn__brand { display: inline-flex; align-items: center; gap: 0.45rem; color: var(--ps-text); text-decoration: none; font-family: var(--ps-font-heading); font-weight: 700; font-size: var(--ps-step-0); letter-spacing: -0.02em; }",
            "& .sn__mark { width: 1.35em; height: 1.35em; }",
            "& .sn__links { display: flex; align-items: center; gap: 0.2rem 1.4rem; flex-wrap: wrap; }",
            "& .nav__link { color: var(--ps-text); text-decoration: none; font-size: var(--ps-step-0); padding-block: 0.25em; border-bottom: 1px solid transparent; transition: color .15s, border-color .15s; }",
            "& .nav__link:hover { color: var(--ps-accent-text); }",
            "& .nav__link.is-current { border-bottom-color: var(--ps-accent); }",
            "& .nav__link--button { background: var(--ps-accent); color: var(--ps-on-accent); padding: 0.45em 1em; border-radius: var(--ps-button-radius, 8px); border: 0; }",
            "& .nav__link--button:hover { color: var(--ps-on-accent); background: color-mix(in oklab, var(--ps-accent), var(--ps-text) 12%); }",
            "@media (max-width: 40rem) { & .sn__links { gap: 0.2rem 0.9rem; } & .nav__link { font-size: var(--ps-step--1); } }",
        ]
    ),
}

HERO = {
    "id": "sharp/hero",
    "version": "1.0.0",
    "name": "Sharp hero",
    "category": "Headers",
    "icon": "layout-top",
    "fields": [
        {"key": "eyebrow", "type": "text", "label": "Small line above"},
        {
            "key": "lead",
            "type": "text",
            "label": "First words (shaded)",
            "default": "Sharp",
            "help": "Drawn in the accent gradient, before the rest of the heading",
        },
        {"key": "heading", "type": "text", "label": "Rest of the heading", "default": "ideas, clean execution."},
        {"key": "text", "type": "text", "label": "Text", "multiline": True},
        {
            "key": "buttons",
            "type": "list",
            "label": "Buttons",
            "max": 2,
            "fields": [
                {"key": "label", "type": "text", "label": "Label"},
                {"key": "link", "type": "link", "label": "Link"},
                {"key": "style", "type": "select", "label": "Style", "options": ["primary", "secondary"]},
            ],
        },
    ],
    "variations": [
        {"id": "left", "name": "Left"},
        {
            "id": "centered",
            "name": "Centred",
            "css": "& .sh__inner { text-align: center; } & .sh__heading, & .sh__text { margin-inline: auto; } & .ps-buttons { justify-content: center; }",
        },
    ],
    "html": (
        '<section class="sh">\n'
        '  <div class="ps-container sh__inner">\n'
        '    {{#if eyebrow}}<p class="sh__eyebrow">{{eyebrow}}</p>{{/if}}\n'
        '    <h1 class="sh__heading">{{#if lead}}<span class="sh__lead">{{lead}}</span> {{/if}}{{heading}}</h1>\n'
        '    {{#if text}}<p class="sh__text">{{text}}</p>{{/if}}\n'
        "    {{> buttons buttons}}\n"
        "  </div>\n"
        "</section>"
    ),
    "css": "\n".join(
        [
            "& .sh { padding-block: var(--ps-space-xl); }",
            "& .sh__eyebrow { font-size: var(--ps-step--1); font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; color: var(--ps-accent-text); margin: 0 0 var(--ps-space-s); }",
            "& .sh__heading { font-size: clamp(2.6rem, 1.4rem + 5.4vw, 6rem); line-height: 1; letter-spacing: -0.035em; font-weight: 700; color: var(--ps-accent-text); margin: 0 0 var(--ps-space-m); max-width: 22ch; }",
            "& .sh__lead { background: linear-gradient(100deg, var(--ps-accent-2), var(--ps-accent-text)); -webkit-background-clip: text; background-clip: text; color: transparent; }",
            "& .sh__text { font-size: var(--ps-step-1); color: var(--ps-muted); max-width: 56ch; margin: 0 0 var(--ps-space-m); }",
            "& .ps-buttons { margin-top: var(--ps-space-s); }",
        ]
    ),
}

STATEMENT = {
    "id": "sharp/statement",
    "version": "1.0.0",
    "name": "Big statement",
    "category": "Content",
    "icon": "heading",
    "fields": [
        {"key": "heading", "type": "text", "label": "Statement", "default": "Say the one thing that matters."},
        {"key": "text", "type": "text", "label": "Text", "multiline": True},
    ],
    "html": (
        '<section class="ss">\n'
        '  <div class="ps-container ss__inner">\n'
        '    <h2 class="ss__heading">{{heading}}</h2>\n'
        '    {{#if text}}<p class="ss__text">{{text}}</p>{{/if}}\n'
        "  </div>\n"
        "</section>"
    ),
    "css": "\n".join(
        [
            "& .ss { padding-block: var(--ps-space-xl); }",
            "& .ss__inner { text-align: center; }",
            "& .ss__heading { font-size: clamp(2.2rem, 1.4rem + 3.4vw, 4.2rem); line-height: 1.05; letter-spacing: -0.03em; max-width: 20ch; margin: 0 auto var(--ps-space-m); }",
            "& .ss__text { font-size: var(--ps-step-1); color: var(--ps-muted); max-width: 64ch; margin: 0 auto; }",
        ]
    ),
}

CALLOUT = {
    "id": "sharp/callout",
    "version": "1.0.0",
    "name": "Callout with a button",
    "category": "Actions",
    "icon": "quote",
    "fields": [
        {
            "key": "quote",
            "type": "text",
            "label": "What to say",
            "multiline": True,
            "default": "A sentence that reassures, and points to the next step.",
        },
        {
            "key": "buttons",
            "type": "list",
            "label": "Buttons",
            "max": 2,
            "fields": [
                {"key": "label", "type": "text", "label": "Label"},
                {"key": "link", "type": "link", "label": "Link"},
                {"key": "style", "type": "select", "label": "Style", "options": ["primary", "secondary"]},
            ],
        },
    ],
    "html": (
        '<section class="sc">\n'
        '  <div class="ps-container">\n'
        '    <div class="sc__box">\n'
        '      <blockquote class="sc__quote">{{quote}}</blockquote>\n'
        "      {{> buttons buttons}}\n"
        "    </div>\n"
        "  </div>\n"
        "</section>"
    ),
    "css": "\n".join(
        [
            "& .sc { padding-block: var(--ps-space-l) var(--ps-space-xl); }",
            "& .sc__box { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--ps-space-m); padding: var(--ps-space-l); border-left: 3px solid var(--ps-accent); background: var(--ps-surface); border-radius: 0 var(--ps-radius) var(--ps-radius) 0; }",
            "& .sc__quote { margin: 0; flex: 1 1 28rem; font-family: var(--ps-font-heading); font-size: var(--ps-step-2); line-height: 1.25; letter-spacing: -0.015em; }",
        ]
    ),
}

FOOTER = {
    "id": "sharp/footer",
    "version": "1.1.0",
    "name": "Sharp footer",
    "category": "Footers",
    "icon": "layout-bottom",
    "placement": "footer",
    "fields": [
        {
            "key": "logo",
            "type": "image",
            "label": "Logo (optional)",
            "help": "For this page only. Left empty, the footer shows your logo from Design → Brand, or the site's name if there isn't one",
        },
        {"key": "text", "type": "text", "label": "A line about you", "multiline": True},
        {"key": "menuHeading", "type": "text", "label": "Menu heading", "default": "Menu"},
        {"key": "contactsHeading", "type": "text", "label": "Contacts heading", "default": "Contacts"},
        {"key": "socialHeading", "type": "text", "label": "Social heading", "default": "Socials"},
        {
            "key": "social",
            "type": "list",
            "label": "Social links",
            "max": 8,
            "fields": [
                {"key": "icon", "type": "image", "label": "Icon", "help": "A small square picture (SVG works best)"},
                {"key": "label", "type": "text", "label": "Name", "help": "Read out to screen readers"},
                {"key": "link", "type": "link", "label": "Link"},
            ],
        },
    ],
    "html": (
        '<footer class="sf">\n'
        '  <div class="ps-container sf__cols">\n'
        '    <div class="sf__col sf__about">\n'
        '      <p class="sf__brand">{{#if logo}}<img class="ps-logo" src="{{logo}}" alt="{{site.name}}" height="32">{{else}}{{> logo}}{{/if}}</p>\n'
        '      {{#if text}}<p class="sf__text">{{text}}</p>{{/if}}\n'
        "    </div>\n"
        '    <div class="sf__col">\n'
        '      {{#if menuHeading}}<h3 class="sf__heading">{{menuHeading}}</h3>{{/if}}\n'
        '      <nav class="sf__menu" aria-label="Footer">{{> menu}}</nav>\n'
        "    </div>\n"
        '    <div class="sf__col">\n'
        '      {{#if contactsHeading}}<h3 class="sf__heading">{{contactsHeading}}</h3>{{/if}}\n'
        '      <p class="sf__contacts">{{#if globals.email}}<a href="mailto:{{globals.email}}">{{globals.email}}</a>{{/if}}'
        '{{#if globals.phone}}<a href="tel:{{globals.phone}}">{{globals.phone}}</a>{{/if}}</p>\n'
        '      {{#if social}}{{#if socialHeading}}<h3 class="sf__heading sf__heading--next">{{socialHeading}}</h3>{{/if}}'
        '<ul class="sf__social" role="list">{{#each social}}<li><a href="{{link}}" aria-label="{{label}}"><img src="{{icon}}" alt="" width="22" height="22"></a></li>{{/each}}</ul>{{/if}}\n'
        "    </div>\n"
        "  </div>\n"
        '  <p class="ps-container sf__legal">© {{year}} {{#if globals.copyright}}{{globals.copyright}}{{else}}{{site.name}}{{/if}}. All rights reserved.</p>\n'
        "</footer>"
    ),
    "css": "\n".join(
        [
            "& .sf { padding-block: var(--ps-space-l) var(--ps-space-m); border-top: 1px solid var(--ps-border); }",
            "& .sf__cols { display: grid; gap: var(--ps-space-l); grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); }",
            "& .sf__brand { font-family: var(--ps-font-heading); font-weight: 700; font-size: var(--ps-step-3); letter-spacing: -0.03em; line-height: 1; margin: 0 0 var(--ps-space-s); }",
            "& .sf__text { color: var(--ps-muted); max-width: 30ch; margin: 0; }",
            "& .sf__heading { font-size: var(--ps-step-3); line-height: 1.1; letter-spacing: -0.03em; margin: 0 0 var(--ps-space-s); }",
            "& .sf__heading--next { margin-top: var(--ps-space-m); }",
            "& .sf__menu { display: flex; flex-direction: column; align-items: flex-start; gap: 0.45rem; }",
            "& .nav__link { color: var(--ps-text); text-decoration: none; border-bottom: 1px solid transparent; }",
            "& .nav__link:hover { color: var(--ps-accent-text); }",
            "& .nav__link.is-current { border-bottom-color: var(--ps-accent); }",
            "& .nav__link--button { color: var(--ps-accent-text); }",
            "& .sf__contacts { display: flex; flex-direction: column; gap: 0.25rem; margin: 0; }",
            "& .sf__contacts a { color: var(--ps-text); text-underline-offset: 0.2em; }",
            "& .sf__contacts a:hover { color: var(--ps-accent-text); }",
            "& .sf__social { list-style: none; margin: 0; padding: 0; display: flex; gap: 0.6rem; }",
            "& .sf__social a { display: grid; place-items: center; width: 1.8rem; height: 1.8rem; color: var(--ps-text); }",
            "& .sf__social a { opacity: 0.85; transition: opacity .15s; }",
            "& .sf__social a:hover { opacity: 1; }",
            "& .sf__social img { width: 1.35rem; height: 1.35rem; }",
            "& .sf__legal { margin-top: var(--ps-space-l); text-align: center; font-size: var(--ps-step--1); color: var(--ps-muted); }",
        ]
    ),
}

COMPONENTS = [NAV, HERO, STATEMENT, CALLOUT, FOOTER]

# ---------------------------------------------------------------- the pages

SOCIAL = [
    {"icon": "assets/social-facebook.svg", "label": "Facebook", "link": "https://facebook.com"},
    {"icon": "assets/social-instagram.svg", "label": "Instagram", "link": "https://instagram.com"},
    {"icon": "assets/social-tiktok.svg", "label": "TikTok", "link": "https://tiktok.com"},
]


def frame(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    top = {"component": "sharp/nav", "values": {"mark": "assets/mark.svg", "sticky": True}}
    signup = {
        "component": "studio/signup",
        "values": {
            "heading": "Subscribe to our newsletter",
            "intro": "Product news and the odd mischievous tip, about once a month.",
            "askName": False,
            "button": "Subscribe",
            "note": "No spam. Unsubscribe any time.",
            "style": "band",
        },
    }
    bottom = {
        "component": "sharp/footer",
        "values": {
            "text": "{{globals.footerText}}",
            "menuHeading": "Menu",
            "contactsHeading": "Contacts",
            "socialHeading": "Socials",
            "social": SOCIAL,
        },
    }
    return [top, *sections, signup, bottom]


def header(eyebrow: str, heading: str, text: str) -> dict[str, Any]:
    return {"component": "core/page-header", "values": {"eyebrow": eyebrow, "heading": heading, "text": text}}


def cards(
    heading: str, intro: str, items: list[tuple[str, str, str]], eyebrow: str = "", variant: str = "standard"
) -> dict[str, Any]:
    section: dict[str, Any] = {
        "component": "core/cards-grid",
        "values": {
            "eyebrow": eyebrow,
            "heading": heading,
            "intro": intro,
            "cards": [{"icon": i, "title": t, "text": x, "link": ""} for i, t, x in items],
        },
    }
    if variant != "standard":
        section["variant"] = variant
    return section


PAGES = [
    {
        "id": "home",
        "slug": "/",
        "title": "Home",
        "seo": {"description": "Email with personality and sharp execution."},
        "sections": frame(
            [
                {
                    "component": "sharp/hero",
                    "values": {
                        "eyebrow": "Email with personality",
                        "lead": "Wicked",
                        "heading": "email, sharp execution.",
                        "text": "{{globals.siteName}} is an email system built with a deliberate point of view, a focused product, and a little mischief in the details.",
                        "buttons": [{"label": "Explore features", "link": "/features", "style": "primary"}],
                    },
                },
                {
                    "component": "sharp/statement",
                    "values": {
                        "heading": "Email can be useful without sounding like a committee.",
                        "text": "Most inbox software plays it safe. {{globals.siteName}} keeps the clarity and drops the bureaucracy, so communication can speak plainly.",
                    },
                },
                cards(
                    "Built to be focused",
                    "Three principles shape the product, and each one keeps the focus on the work at hand.",
                    [
                        (
                            "feather",
                            "Character first",
                            "A distinct voice and attitude that makes everyday email feel less like paperwork.",
                        ),
                        (
                            "layers",
                            "Clear by design",
                            "A clean, interface-led experience where the product and its purpose stay easy to read.",
                        ),
                        (
                            "pen-tool",
                            "Focused execution",
                            "A product that does its job with precision rather than piling on noise.",
                        ),
                    ],
                ),
                {
                    "component": "core/cta",
                    "variant": "split",
                    "values": {
                        "heading": "Ready for email with attitude?",
                        "text": "",
                        "buttons": [
                            {"label": "View pricing", "link": "/pricing", "style": "primary"},
                            {"label": "Get in touch", "link": "/contact", "style": "secondary"},
                        ],
                    },
                },
            ]
        ),
    },
    {
        "id": "features",
        "slug": "/features",
        "title": "Features",
        "seo": {"description": "An uncluttered interface, clear triage and deliberate typography."},
        "sections": frame(
            [
                header(
                    "Design priorities",
                    "Built for deliberate writing and rapid dispatch",
                    "{{globals.siteName}} keeps the interface uncluttered so the focus stays on the message, with a clear, mischievous voice in every detail.",
                ),
                cards(
                    "",
                    "",
                    [
                        (
                            "feather",
                            "Interface focus",
                            "A clean workspace that puts composing and reading front and centre, with nothing competing for attention.",
                        ),
                        (
                            "layers",
                            "Message triage clarity",
                            "Conversations are arranged so you can tell what needs a reply and what can wait, at a glance.",
                        ),
                        (
                            "pen-tool",
                            "Deliberate typography",
                            "A confident type hierarchy makes headers, bodies and actions easy to scan without visual noise.",
                        ),
                    ],
                ),
                cards(
                    "Set up, manage, maintain",
                    "",
                    [
                        ("", "Setup", "Connect your account and arrange the workspace to suit how you write."),
                        ("", "Correspondence", "Compose, reply and sort messages with a layout built around context."),
                        ("", "Maintenance", "Keep the inbox tidy with simple routines that stay out of your way."),
                    ],
                    eyebrow="Three steps",
                    variant="numbered",
                ),
                {
                    "component": "core/cta",
                    "variant": "split",
                    "values": {
                        "heading": "See what it costs",
                        "text": "Plain plans, no hidden fees.",
                        "buttons": [{"label": "View pricing", "link": "/pricing", "style": "primary"}],
                    },
                },
            ]
        ),
    },
    {
        "id": "pricing",
        "slug": "/pricing",
        "title": "Pricing",
        "seo": {"description": "Plans with no hidden fees, for individuals, studios and organisations."},
        "sections": frame(
            [
                header(
                    "Account access",
                    "Plans with no hidden fees",
                    "Choose the account level that fits your sending. Terms stay straightforward, and every tier keeps the core {{globals.siteName}} system within reach.",
                ),
                cards(
                    "Find your tier",
                    "Independent senders, growing teams and organisations each get an account level built around how they send email.",
                    [
                        (
                            "user-check",
                            "Individual",
                            "For independent senders who want a dependable inbox with clear, direct controls.",
                        ),
                        (
                            "users",
                            "Studio",
                            "For small teams that share mail, coordinate replies, and need a sharper working rhythm.",
                        ),
                        (
                            "briefcase",
                            "Organisation",
                            "For growing companies that need administration, access control and a straightforward agreement.",
                        ),
                    ],
                ),
                {
                    "component": "sharp/callout",
                    "values": {
                        "quote": "Clear terms and simple account administration, with no concealed fees. Reach out and we will confirm the right tier for you.",
                        "buttons": [{"label": "Contact team", "link": "/contact", "style": "primary"}],
                    },
                },
            ]
        ),
    },
    {
        "id": "contact",
        "slug": "/contact",
        "title": "Contact",
        "seo": {"description": "Questions about setup, onboarding or feedback: a real person reads every message."},
        "sections": frame(
            [
                header(
                    "Direct dispatch",
                    "Reach the {{globals.siteName}} team",
                    "Send a question about setup, onboarding or general feedback. A real person reads every message and replies by email.",
                ),
                {
                    "component": "studio/form",
                    "values": {
                        "heading": "",
                        "intro": "",
                        "width": "wide",
                        "height": 640,
                    },
                },
            ]
        ),
    },
]

TEMPLATE: dict[str, Any] = {
    "format": "studiosite/1",
    "id": "org.studioapps.templates.sharp",
    "name": "Sharp",
    "version": "0.2.1",
    "author": {"name": "Studio Apps", "url": "https://getstudioapps.com"},
    "license": "MIT",
    "description": "Dark and confident: a lime accent, a gradient hero, big Titillium headings, outlined cards, a newsletter band and a three-column footer. Home, features, pricing and contact.",
    "screenshot": "screenshot.webp",
    "tags": ["product", "dark", "bold", "newsletter"],
    "requiresPages": ">=0.30.0",
    "theme": {
        "colors": {
            "light": {
                "bg": "#F5F6EF",
                "text": "#14160F",
                "accent": "#5A7700",
                "accent-2": "#2E8A3A",
                "muted": "#5B6052",
                "surface": "#EBEDE2",
                "border": "#C7D196",
            },
            "dark": {
                "bg": "#0C0D0F",
                "text": "#F3F4EE",
                "accent": "#D4FF00",
                "accent-2": "#8CDB3E",
                "muted": "#A3A7AD",
                "surface": "#16181B",
                "border": "#3E4C12",
            },
        },
        "darkMode": "custom",
        "fonts": {"heading": "Titillium Web", "body": "Open Sans"},
        "radius": "10px",
        "buttons": "rounded",
        "maxWidth": "1200px",
        "spacing": "airy",
        "modeSwitch": True,
        "logo": {"main": "assets/logo-light.svg", "dark": "assets/logo-dark.svg", "mark": "assets/mark.svg"},
        "style": {
            "headings": "bold",
            "tracking": "tight",
            "labels": "accent",
            "cards": "outlined",
            "images": "brand",
            "icons": "plain",
            "feature": "light",
            "motion": "rise",
        },
        "fontFiles": [
            {
                "family": "Titillium Web",
                "file": "assets/fonts/titillium-web-400.woff2",
                "weight": "400",
                "style": "normal",
            },
            {
                "family": "Titillium Web",
                "file": "assets/fonts/titillium-web-600.woff2",
                "weight": "600",
                "style": "normal",
            },
            {
                "family": "Titillium Web",
                "file": "assets/fonts/titillium-web-700.woff2",
                "weight": "700",
                "style": "normal",
            },
            {"family": "Open Sans", "file": "assets/fonts/open-sans.woff2", "weight": "300 800", "style": "normal"},
            {
                "family": "Open Sans",
                "file": "assets/fonts/open-sans-italic.woff2",
                "weight": "300 800",
                "style": "italic",
            },
        ],
    },
    "components": COMPONENTS,
    "requires": [
        "core/cards-grid@^1",
        "core/cta@^1",
        "core/page-header@^1",
        "studio/form@^1",
        "studio/signup@^1",
    ],
    "globals": {
        "siteName": "wickedmail",
        "description": "Email with personality and sharp execution.",
        "nav": [
            {"label": "Home", "page": "home"},
            {"label": "Features", "page": "features"},
            {"label": "Pricing", "page": "pricing"},
            {"label": "Contact", "page": "contact"},
        ],
        "email": "hello@example.com",
        "phone": "+61 8 0000 0000",
        "footerText": "Email with personality and sharp execution.",
        "copyright": "wickedmail",
    },
    "globalsSchema": [
        {"key": "email", "type": "text", "label": "Contact email", "multiline": False},
        {"key": "phone", "type": "text", "label": "Contact phone", "multiline": False},
        {"key": "footerText", "type": "text", "label": "Footer text", "multiline": True},
        {"key": "copyright", "type": "text", "label": "Copyright holder", "multiline": False},
    ],
    "pages": PAGES,
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "template.json").write_text(json.dumps(TEMPLATE, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT / 'template.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
