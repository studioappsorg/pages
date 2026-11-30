"""Sites on their own domains, through the server's shared Caddy (studio-edge).

The shared Caddy holds ports 80 and 443 and gets every certificate. For each site with a domain,
PublishStudio writes a block into its own site file for the edge:

    lumen.example {                       the site, passed to this app
        import studio publishstudio
        reverse_proxy publishstudio-app:8080
    }
    www.lumen.example {                   the same name with www, sent on to the site
        import studio publishstudio
        redir https://lumen.example{uri} permanent
    }

The app then serves the site's published files itself (see sitehost.py), so the edge needs no
access to PublishStudio's folders, and download counts (/dl/<item>) work as in development.

The app runs in a container and can't change the edge itself. It writes the site file to
<edge dir>/publishstudio-sites.caddy; on the server, a systemd path unit set up by the
installer notices and runs `publishstudio apply-domains`, which hands the file to
`studioapps site add` (Caddy checks the whole configuration first) and writes the outcome to
<edge dir>/status.json, which the domain screen shows.

<edge dir>/domains.json maps each domain to its site. Behind StudioHub every account's sites
are in it, so two accounts can never claim the same domain.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import ipaddress
import json
import os
import re
import socket
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .config import Settings
from .db import now, transaction
from .editing import Conflict

SITE_FILE = "publishstudio-sites.caddy"
EDGE_NAME = "publishstudio-sites"
"""The name the site file is added to the edge under (`studioapps site add <name>`)."""

_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_DOMAIN = re.compile(rf"^(?:{_LABEL}\.)+(?:[a-z]{{2,63}}|xn--[a-z0-9-]{{1,59}})$")

# Cloudflare's proxy addresses (https://www.cloudflare.com/ips/), to explain a proxied domain.
_CLOUDFLARE = [
    ipaddress.ip_network(n)
    for n in (
        "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
        "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
        "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
        "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
        "2a06:98c0::/29", "2c0f:f248::/32",
    )
]  # fmt: skip


def normalise(value: Any) -> str:
    """A domain as typed ("https://Lumen.Example/") → "lumen.example", or Conflict."""
    text = str(value or "").strip().lower()
    if "://" in text:
        text = urlsplit(text).hostname or ""
    text = text.split("/")[0].rstrip(".")
    try:
        text = text.encode("idna").decode("ascii") if text and not text.isascii() else text
    except UnicodeError:
        text = ""
    if not text or len(text) > 253 or not _DOMAIN.match(text):
        raise Conflict("That doesn't look like a domain. Type it like example.com or www.example.com.")
    return text


def companion(domain: str) -> str:
    """The same name with or without www."""
    return domain[4:] if domain.startswith("www.") else f"www.{domain}"


# --------------------------------------------------------------------------- the registry


def _registry_path(settings: Settings) -> Path:
    return settings.edge_folder / "domains.json"


@contextlib.contextmanager
def _locked(settings: Settings) -> Iterator[None]:
    folder = settings.edge_folder
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def load_registry(settings: Settings) -> dict[str, dict[str, str]]:
    try:
        data = json.loads(_registry_path(settings).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def _write(path: Path, text: str) -> None:
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write(text)
    os.chmod(temp, 0o644)
    os.replace(temp, path)


def caddy_file(registry: dict[str, dict[str, str]], upstream: str) -> str:
    lines = [
        "# Written by PublishStudio: one block for each site on its own domain.",
        "# Changed from PublishStudio's domain screen; `publishstudio apply-domains` hands it to the edge.",
    ]
    for domain in sorted(registry):
        entry = registry[domain]
        lines += ["", f"{domain} {{", "\timport studio publishstudio", f"\treverse_proxy {upstream}", "}"]
        if entry.get("other"):
            lines += [
                "",
                f"{entry['other']} {{",
                "\timport studio publishstudio",
                f"\tredir https://{domain}{{uri}} permanent",
                "}",
            ]
    return "\n".join(lines) + "\n"


def _save_registry(settings: Settings, registry: dict[str, dict[str, str]]) -> None:
    _write(_registry_path(settings), json.dumps(registry, indent=2, sort_keys=True) + "\n")
    _write(settings.edge_folder / SITE_FILE, caddy_file(registry, settings.edge_upstream))


def _file_sha(settings: Settings) -> str:
    try:
        return hashlib.sha256((settings.edge_folder / SITE_FILE).read_bytes()).hexdigest()
    except OSError:
        return ""


# --------------------------------------------------------------------------- a site's domain


def _row(conn: Any, site_id: str) -> Any:
    row = conn.execute("SELECT id, domain, other FROM sites WHERE id = ?", (site_id,)).fetchone()
    if row is None:
        from .sites import NotFound

        raise NotFound(site_id)
    return row


def info(settings: Settings, conn: Any, site_id: str) -> dict[str, Any]:
    """What the domain screen shows."""
    row = _row(conn, site_id)
    domain = row["domain"] or ""
    state, message = "none", ""
    if domain and not settings.edge:
        state = "local"
        message = (
            "Behind StudioHub, sites' own domains arrive with a StudioHub update. Until then, publish and"
            " copy the files where you like."
            if settings.hub
            else "Domains go live on a server installed with PublishStudio's installer, behind the shared Caddy."
        )
    elif domain:
        try:
            status = json.loads((settings.edge_folder / "status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            status = {}
        if status.get("sha256") != _file_sha(settings):
            state, message = "pending", "Waiting for the server to pick up the change (a few seconds)."
        elif status.get("ok"):
            state, message = "live", "The server's Caddy serves this domain and gets its certificate."
        else:
            state, message = "failed", str(status.get("message") or "The server's Caddy refused the change.")
    return {
        "domain": domain,
        "other": companion(domain) if domain and row["other"] == "redirect" else "",
        "redirectOther": row["other"] == "redirect",
        "state": state,
        "message": message,
        "serverIps": list(settings.server_ips),
    }


def set_domain(settings: Settings, conn: Any, site_id: str, value: Any, redirect_other: bool) -> dict[str, Any]:
    _row(conn, site_id)
    domain = normalise(value)
    other = companion(domain) if redirect_other else ""
    own = urlsplit(settings.base_url).hostname or ""
    if own in (domain, other):
        raise Conflict(f"{own} is PublishStudio's own address. Use a different domain for the site.")
    folder = str(settings.data_dir)
    with _locked(settings):
        registry = load_registry(settings)
        taken = {
            name
            for key, entry in registry.items()
            if (entry.get("folder"), entry.get("site")) != (folder, site_id)
            for name in (key, entry.get("other", ""))
            if name
        }
        clash = next((n for n in (domain, other) if n and n in taken), None)
        if clash:
            raise Conflict(f"{clash} is already used by another site on this server.")
        registry = {k: v for k, v in registry.items() if (v.get("folder"), v.get("site")) != (folder, site_id)}
        registry[domain] = {"folder": folder, "site": site_id, "other": other}
        with transaction(conn):
            conn.execute(
                "UPDATE sites SET domain = ?, other = ?, updated_at = ? WHERE id = ?",
                (domain, "redirect" if redirect_other else "none", now(), site_id),
            )
        _save_registry(settings, registry)
    return info(settings, conn, site_id)


def clear_domain(settings: Settings, conn: Any, site_id: str) -> dict[str, Any]:
    _row(conn, site_id)
    folder = str(settings.data_dir)
    with _locked(settings):
        registry = load_registry(settings)
        registry = {k: v for k, v in registry.items() if (v.get("folder"), v.get("site")) != (folder, site_id)}
        with transaction(conn):
            conn.execute("UPDATE sites SET domain = NULL, updated_at = ? WHERE id = ?", (now(), site_id))
        _save_registry(settings, registry)
    return info(settings, conn, site_id)


def forget_site(settings: Settings, site_id: str) -> None:
    """A deleted site leaves the registry (and the edge)."""
    folder = str(settings.data_dir)
    with _locked(settings):
        registry = load_registry(settings)
        kept = {k: v for k, v in registry.items() if (v.get("folder"), v.get("site")) != (folder, site_id)}
        if kept != registry:
            _save_registry(settings, kept)


# --------------------------------------------------------------------------- DNS


def _addresses(name: str) -> list[str]:
    try:
        found = socket.getaddrinfo(name, None, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        return []
    return sorted({str(item[4][0]) for item in found})


def check_dns(settings: Settings, domain: str, other: str) -> dict[str, Any]:
    """Does the domain point at this server? Plain words on what to change if not."""
    names = [n for n in (domain, other) if n]
    results = []
    all_ok = True
    for name in names:
        found = _addresses(name)
        cloudflare = any(
            any(ipaddress.ip_address(a) in net for net in _CLOUDFLARE if net.version == ipaddress.ip_address(a).version)
            for a in found
        )
        ok = bool(found) and (cloudflare or not settings.server_ips or any(a in settings.server_ips for a in found))
        all_ok = all_ok and ok
        if not found:
            advice = "No address yet. Add an A record pointing to this server."
        elif cloudflare:
            advice = (
                "Proxied by Cloudflare. That works: set SSL/TLS to Full (strict) in Cloudflare, so visitors"
                " get a real certificate all the way."
            )
        elif ok:
            advice = "Points to this server."
        else:
            advice = "Points somewhere else. Change its A record to this server's address."
        results.append({"name": name, "addresses": found, "ok": ok, "cloudflare": cloudflare, "advice": advice})
    return {"ok": all_ok, "names": results, "serverIps": list(settings.server_ips)}


# --------------------------------------------------------------------------- serving


class Lookup:
    """Host → (data folder, site id), re-read when domains.json changes."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._stamp: tuple[int, int] | None = None
        self._map: dict[str, tuple[str, str]] = {}

    def __call__(self, host: str) -> tuple[str, str] | None:
        path = _registry_path(self.settings)
        try:
            info_ = path.stat()
            stamp = (info_.st_mtime_ns, info_.st_size)
        except OSError:
            return None
        if stamp != self._stamp:
            self._map = {
                domain: (entry["folder"], entry["site"])
                for domain, entry in load_registry(self.settings).items()
                if entry.get("folder") and entry.get("site")
            }
            self._stamp = stamp
        return self._map.get(host)
