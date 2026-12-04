"""0.8: the command line, and backup and restore."""

from __future__ import annotations

import io
import sqlite3
import tarfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import backup, cli
from studioapps.pages.config import Settings


@pytest.fixture
def env(settings: Settings, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """A set-up install, and the command line pointed at it."""
    monkeypatch.setenv("PAGES_DATA_DIR", str(settings.data_dir))
    monkeypatch.delenv("STUDIO_HUB", raising=False)
    return settings


def test_backup_and_restore(env: Settings, client: TestClient, site_id: str, capsys: Any, tmp_path: Path) -> None:
    target = tmp_path / "b.tar.gz"
    assert cli.main(["backup", str(target)]) == 0
    assert "Backed up" in capsys.readouterr().out
    assert target.stat().st_mode & 0o777 == 0o600
    with tarfile.open(target) as tar:
        names = tar.getnames()
    assert "pages-backup.json" in names and "data/pages.db" in names
    assert f"data/sites/{site_id}/site.db" in names and not any(n.endswith("-wal") for n in names)

    # Change something, restore, and it's back as it was.
    client.put(f"/api/v1/sites/{site_id}/publishing", json={"value": {"url": "https://changed.example"}})
    (env.data_dir / "stray.txt").write_text("x")
    assert cli.main(["restore", str(target)]) == 0
    assert not (env.data_dir / "stray.txt").exists()
    conn = sqlite3.connect(env.data_dir / "sites" / site_id / "site.db")
    assert "changed.example" not in conn.execute("SELECT settings FROM site").fetchone()[0]
    conn.close()


def _evil(tmp_path: Path, name: str, link: bool = False) -> Path:
    path = tmp_path / "evil.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for member_name, data in (("pages-backup.json", b"{}"), (name, b"x")):
            info = tarfile.TarInfo(member_name)
            if link and member_name == name:
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
            else:
                info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


@pytest.mark.parametrize(("name", "link"), [("../x", False), ("/etc/x", False), ("data/../../x", False),
                                            ("other/x", False), ("data/link", True)])  # fmt: skip
def test_restore_refuses_unsafe_archives(tmp_path: Path, name: str, link: bool) -> None:
    with pytest.raises(backup.BackupError):
        backup.restore(_evil(tmp_path, name, link), tmp_path / "data")


def test_restore_refuses_other_archives(tmp_path: Path) -> None:
    path = tmp_path / "x.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        info = tarfile.TarInfo("data/x")
        tar.addfile(info, io.BytesIO(b""))
    with pytest.raises(backup.BackupError, match="isn't a Pages backup"):
        backup.restore(path, tmp_path / "data")


def test_sites_publish_and_reset_password(env: Settings, client: TestClient, site_id: str, capsys: Any) -> None:
    assert cli.main(["sites"]) == 0
    assert site_id in capsys.readouterr().out
    assert cli.main(["publish", site_id]) == 0
    assert "3 pages" in capsys.readouterr().out
    assert (env.sites_dir / site_id / "public" / "index.html").is_file()
    assert cli.main(["publish", "nope"]) == 1
    assert cli.main(["publish", "--all"]) == 0

    from conftest import OWNER

    assert cli.main(["reset-password", "--email", OWNER["email"]]) == 0
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("New password for"))
    password = line.rsplit(": ", 1)[1]
    assert client.get("/api/v1/auth/me").status_code == 401  # their sessions ended
    r = client.post("/api/v1/auth/login", json={"email": OWNER["email"], "password": password})
    assert r.status_code == 200
    assert cli.main(["reset-password", "--email", "nobody@example.com"]) == 1


def test_template_install(env: Settings, capsys: Any) -> None:
    import zipfile

    from conftest import OWNER  # noqa: F401  (the install is set up by the fixture)

    folder = Path(__file__).resolve().parents[2] / "starter-templates" / "quiet"
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for path in folder.rglob("*"):
            if path.is_file():
                z.write(path, path.relative_to(folder).as_posix())
    zip_path = env.data_dir.parent / "quiet.zip"
    zip_path.write_bytes(data.getvalue())
    assert cli.main(["template", "install", str(zip_path)]) == 0
    assert "Installed" in capsys.readouterr().out
    zip_path.write_bytes(b"not a zip")
    assert cli.main(["template", "install", str(zip_path)]) == 1


@pytest.mark.parametrize("hub", [False, True])
def test_serve_leaves_the_gateway_check_its_address(hub: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Behind StudioHub uvicorn mustn't put X-Forwarded-For's address in place of the gateway's,
    or GatewayOnly sees the browser and turns every request away."""
    import argparse

    import uvicorn

    from studioapps.pages import cli

    monkeypatch.setenv("PAGES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_GATEWAY_IPS", "172.31.250.2")
    if hub:
        monkeypatch.setenv("STUDIO_HUB", "on")
    else:
        monkeypatch.delenv("STUDIO_HUB", raising=False)
    seen: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda *a, **kw: seen.update(kw))
    cli._serve(argparse.Namespace(host="127.0.0.1", port=8080))
    assert seen["proxy_headers"] is (not hub)
