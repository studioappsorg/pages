"""Runtime configuration.

Every setting has a working default, so a source checkout and `docker run` both work with no
environment variables. Override with PUBLISHSTUDIO_* variables where needed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# In a source checkout these sit at the repository root; the Docker image copies them to /app.
_REPO = Path(__file__).resolve().parents[2]


def _path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else default


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path
    """Holds the main database and one folder per site. Mounted as a volume in Docker."""

    base_url: str = "http://localhost:8040"
    """Public address of the app itself (not of the sites it publishes)."""

    web_dir: Path = field(default=_REPO / "web" / "dist")
    """The built web app (`web/dist`)."""

    components_dir: Path = field(default=_REPO / "core-components")
    """The built-in component library: one JSON file per component."""

    starters_dir: Path = field(default=_REPO / "starter-templates")
    """Starter templates, one folder each (zipped at release time)."""

    seed_sample: bool = True
    """Create a sample site from the Product site starter when there are no sites yet."""

    @property
    def main_database(self) -> Path:
        return self.data_dir / "publishstudio.db"

    @property
    def sites_dir(self) -> Path:
        return self.data_dir / "sites"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            data_dir=_path("PUBLISHSTUDIO_DATA_DIR", _REPO / ".data"),
            base_url=os.environ.get("PUBLISHSTUDIO_BASE_URL", "http://localhost:8040").rstrip("/"),
            web_dir=_path("PUBLISHSTUDIO_WEB_DIR", _REPO / "web" / "dist"),
            components_dir=_path("PUBLISHSTUDIO_COMPONENTS_DIR", _REPO / "core-components"),
            starters_dir=_path("PUBLISHSTUDIO_STARTERS_DIR", _REPO / "starter-templates"),
            seed_sample=os.environ.get("PUBLISHSTUDIO_SEED_SAMPLE", "1") != "0",
        )
