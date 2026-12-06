"""Runtime configuration.

Every setting has a working default, so a source checkout and `docker run` both work with no
environment variables. Override with PAGES_* variables where needed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

# In a source checkout these sit at the repository root; the Docker image copies them to /app.
_REPO = Path(__file__).resolve().parents[3]


def _path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else default


def _on(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("on", "1", "true", "yes")


def _list(name: str) -> tuple[str, ...]:
    return tuple(v.strip() for v in os.environ.get(name, "").split(",") if v.strip())


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path
    """Holds the main database and one folder per site. Mounted as a volume in Docker."""

    base_url: str = "http://localhost:8040"
    """Public address of the app itself (not of the sites it publishes)."""

    web_dir: Path = field(default=_REPO / "web" / "dist")
    """The built web app (`web/dist`)."""

    components_dir: Path = field(default=_REPO / "core-sections")
    """The built-in section types: a folder each, with its variations."""

    libraries_dir: Path = field(default=_REPO / "core-libraries")
    """The known script libraries sections may use: a folder each, pinned."""

    starters_dir: Path = field(default=_REPO / "starter-templates")
    """Starter templates, one folder each (zipped at release time)."""

    seed_sample: bool = True
    """Create a sample site from the Product site starter when there are no sites yet."""

    # --- On a server (written by the installer) -----------------------------------------------

    edge: bool = False
    """Behind the server's shared Caddy (studio-edge, PAGES_EDGE=on): sites' own domains
    go live through it. Off on a development computer."""

    edge_dir: Path | None = None
    """Where the domain registry and the edge's site file are written (PAGES_EDGE_DIR).
    Defaults to <data>/edge. Behind StudioHub it's shared by every account."""

    edge_upstream: str = "pages-app:8080"
    """How the shared Caddy reaches this app (its alias on the studioapps network)."""

    server_ips: tuple[str, ...] = ()
    """This server's public addresses (PAGES_SERVER_IPS), for checking a domain's DNS."""

    geo_dir: Path | None = None
    """Where the location database for detailed visits is kept (PAGES_GEO_DIR); <data>/geo."""

    geo_download: bool = True
    """Whether to download that database from DB-IP each month (PAGES_GEO_DOWNLOAD=off to stop;
    then put dbip-city-lite.mmdb there yourself, or locations stay blank)."""

    trusted_proxies: str = "127.0.0.1"
    """Whose X-Forwarded-For to believe (PAGES_TRUSTED_PROXIES): the edge, 172.31.250.2."""

    # --- Behind StudioHub (STUDIO_HUB=on); see hub.py -----------------------------------------

    hub: bool = False
    """StudioHub signs people in and says what role they have. Its accounts each get their own
    Pages data folder, <hub data>/<username>/pages/."""

    hub_root: Path | None = None
    """The hub's data folder, holding every account's folder (behind the hub only)."""

    base_path: str = ""
    """Where the hub serves the app, e.g. /pages (STUDIO_BASE_PATH)."""

    hub_url: str = ""
    """The hub's internal address (STUDIO_HUB_URL), for its keys and the user list."""

    app_credential: str = ""
    """This install's credential for the hub's API (STUDIO_APP_CREDENTIAL)."""

    gateway_ips: tuple[str, ...] = ()
    """The gateway's addresses (STUDIO_GATEWAY_IPS): the only ones whose X-Studio-* headers count."""

    @property
    def root(self) -> Path:
        """Everything this install keeps: the hub's data folder behind StudioHub, else data_dir."""
        return self.hub_root or self.data_dir

    def for_account(self, username: str) -> Settings:
        """Behind StudioHub: the settings for one account's own folder, <hub data>/<username>/pages."""
        if self.hub_root is None:
            return self
        return replace(self, data_dir=self.hub_root / username / "pages")

    @property
    def edge_folder(self) -> Path:
        return self.edge_dir or self.data_dir / "edge"

    @property
    def geo_folder(self) -> Path:
        return self.geo_dir or self.data_dir / "geo"

    @property
    def main_database(self) -> Path:
        return self.data_dir / "pages.db"

    @property
    def sites_dir(self) -> Path:
        return self.data_dir / "sites"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @classmethod
    def from_env(cls) -> Settings:
        data = _path("PAGES_DATA_DIR", _REPO / ".data")
        hub = _on("STUDIO_HUB")
        own = data / "_apps" / "pages" if hub else data
        return cls(
            data_dir=own,
            edge=_on("PAGES_EDGE"),
            edge_dir=_path("PAGES_EDGE_DIR", own / "edge"),
            edge_upstream=os.environ.get("PAGES_EDGE_UPSTREAM", "pages-app:8080").strip(),
            server_ips=_list("PAGES_SERVER_IPS"),
            geo_dir=_path("PAGES_GEO_DIR", own / "geo"),
            geo_download=os.environ.get("PAGES_GEO_DOWNLOAD", "on").strip().lower() not in ("off", "0", "false", "no"),
            trusted_proxies=os.environ.get("PAGES_TRUSTED_PROXIES", "127.0.0.1").strip() or "127.0.0.1",
            hub=hub,
            hub_root=data if hub else None,
            base_path=os.environ.get("STUDIO_BASE_PATH", "").strip().rstrip("/"),
            hub_url=os.environ.get("STUDIO_HUB_URL", "").strip().rstrip("/"),
            app_credential=os.environ.get("STUDIO_APP_CREDENTIAL", "").strip(),
            gateway_ips=_list("STUDIO_GATEWAY_IPS"),
            base_url=os.environ.get("PAGES_BASE_URL", "http://localhost:8040").rstrip("/"),
            web_dir=_path("PAGES_WEB_DIR", _REPO / "web" / "dist"),
            components_dir=_path("PAGES_COMPONENTS_DIR", _REPO / "core-sections"),
            libraries_dir=_path("PAGES_LIBRARIES_DIR", _REPO / "core-libraries"),
            starters_dir=_path("PAGES_STARTERS_DIR", _REPO / "starter-templates"),
            seed_sample=os.environ.get("PAGES_SEED_SAMPLE", "1") != "0",
        )
