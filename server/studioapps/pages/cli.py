"""Command line, inside the container (the server's `pages` command wraps these):

    pages serve [--host H] [--port P]
    pages migrate | version
    pages backup [FILE]                  everything, to a .tar.gz (databases copied safely)
    pages restore FILE                   replace everything with a backup (app stopped)
    pages sites                          the sites, their ids and domains
    pages publish SITE|--all             publish a site, or every site
    pages reset-password --email EMAIL   a new password for someone locked out
    pages reset-two-step --email EMAIL   turn off two-step sign-in for someone who's lost their phone
    pages template install ZIP           install a template from a zip

Behind StudioHub, `sites`, `publish`, `reset-password` and `template install` take
--account USERNAME (the hub signs people in, so reset-password isn't needed there).
"""

from __future__ import annotations

import argparse
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import __version__
from .config import Settings
from .db import migrate


def _settings(args: argparse.Namespace) -> Settings:
    settings = Settings.from_env()
    account = getattr(args, "account", None)
    if settings.hub:
        if not account:
            raise SystemExit("Behind StudioHub, say which account with --account USERNAME.")
        from .hub import valid_username

        if not valid_username(account):
            raise SystemExit(f"{account!r} isn't an account username.")
        settings = settings.for_account(account)
    migrate(settings)
    return settings


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    settings = Settings.from_env()
    print(f"StudioApps Pages {__version__} — data in {settings.root}", flush=True)
    uvicorn.run(
        "studioapps.pages.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        # Behind StudioHub the app checks the gateway's own address first (hub.GatewayOnly), then
        # believes its X-Forwarded-For, so uvicorn mustn't swap in the browser's address before that.
        proxy_headers=not settings.hub,
        forwarded_allow_ips=settings.trusted_proxies,
        server_header=False,
    )
    return 0


def _migrate(_: argparse.Namespace) -> int:
    settings = Settings.from_env()
    if settings.hub:
        print("Behind StudioHub each account's databases are brought up to date when it's first opened.")
    applied = migrate(settings)
    print("\n".join(applied) if applied else "Already up to date.")
    return 0


def _version(_: argparse.Namespace) -> int:
    print(__version__)
    return 0


def _backup(args: argparse.Namespace) -> int:
    from .backup import BackupError, create

    settings = Settings.from_env()
    stamp = datetime.now(UTC).strftime("%Y-%m-%d-%H%M%S")
    target = Path(args.file) if args.file else settings.root / "backups" / f"pages-{stamp}.tar.gz"
    try:
        counts = create(settings.root, target)
    except BackupError as exc:
        print(exc, file=sys.stderr)
        return 1
    if not args.quiet:
        print(f"Backed up {counts['databases']} databases and {counts['files']} files to {target}")
    return 0


def _restore(args: argparse.Namespace) -> int:
    from .backup import BackupError, restore

    settings = Settings.from_env()
    try:
        made = restore(Path(args.file), settings.root)
    except (BackupError, OSError) as exc:
        print(f"Couldn't restore: {exc}", file=sys.stderr)
        return 1
    print(f"Restored the backup made {made['created']} by Pages {made['version']}.")
    print("Databases are brought up to date when the app starts. Publish each site again to refresh its files.")
    return 0


def _sites(args: argparse.Namespace) -> int:
    from .sites import main_db

    with main_db(_settings(args)) as conn:
        rows = conn.execute("SELECT id, name, domain FROM sites ORDER BY created_at").fetchall()
    for row in rows:
        print(f"{row['id']}  {row['name']}" + (f"  https://{row['domain']}" if row["domain"] else ""))
    if not rows:
        print("No sites yet.")
    return 0


def _publish(args: argparse.Namespace) -> int:
    from .publish import publish
    from .render.components import core_library
    from .sites import main_db

    settings = _settings(args)
    library = core_library(settings.components_dir, settings.libraries_dir)
    with main_db(settings) as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM sites ORDER BY created_at")]
    chosen = ids if args.all else [args.site]
    if not args.all and args.site not in ids:
        print(f"No site {args.site!r}. See: pages sites", file=sys.stderr)
        return 1
    for site_id in chosen:
        report = publish(settings, site_id, library, "command line")
        print(f"{site_id}: {report['pages']} pages, {report['items']} items; "
              f"{report['written']} files written, {report['removed']} removed")  # fmt: skip
    return 0


def _reset_password(args: argparse.Namespace) -> int:
    from .auth import hash_password
    from .db import transaction
    from .sites import main_db

    settings = _settings(args)
    password = "-".join(secrets.token_urlsafe(6) for _ in range(3))
    with main_db(settings) as conn, transaction(conn):
        row = conn.execute("SELECT id FROM users WHERE email = ? COLLATE NOCASE", (args.email,)).fetchone()
        if row is None:
            print(f"No one signs in as {args.email}.", file=sys.stderr)
            return 1
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
    print(f"New password for {args.email}: {password}")
    print("They can change it after signing in.")
    return 0


def _reset_two_step(args: argparse.Namespace) -> int:
    from .db import transaction
    from .signin import clear
    from .sites import main_db

    settings = Settings.from_env()
    if settings.hub:
        raise SystemExit("Behind StudioHub, two-step sign-in is looked after in StudioHub.")
    migrate(settings)
    with main_db(settings) as conn, transaction(conn):
        row = conn.execute("SELECT id FROM users WHERE email = ?", (args.email,)).fetchone()
        if row is None:
            print(f"No one signs in as {args.email}.", file=sys.stderr)
            return 1
        gone = clear(conn, row["id"])
    print(f"Two-step sign-in is off for {args.email}." if gone else f"It wasn't on for {args.email}.")
    return 0


def _template_install(args: argparse.Namespace) -> int:
    from .render.components import core_library
    from .templates import install_zip

    settings = _settings(args)
    try:
        data = Path(args.zip).read_bytes()
        template, report = install_zip(settings, data, core_library(settings.components_dir, settings.libraries_dir))
    except Exception as exc:  # the checks explain themselves
        print(f"Not installed: {exc}", file=sys.stderr)
        return 1
    print(f"Installed {template['name']} {template['version']} ({template['id']}).")
    for line in getattr(report, "notes", []) or []:
        print(f"  {line}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pages", description="StudioApps Pages")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8040)
    serve.set_defaults(func=_serve)

    commands.add_parser("migrate", help="bring the databases up to date").set_defaults(func=_migrate)
    commands.add_parser("version", help="print the version").set_defaults(func=_version)

    backup = commands.add_parser("backup", help="back up everything to a .tar.gz")
    backup.add_argument("file", nargs="?", help="where to write it (default: <data>/backups/…)")
    backup.add_argument("--quiet", action="store_true")
    backup.set_defaults(func=_backup)

    restore = commands.add_parser("restore", help="replace everything with a backup (stop the app first)")
    restore.add_argument("file")
    restore.set_defaults(func=_restore)

    def with_account(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p.add_argument("--account", help="behind StudioHub: the account's username")
        return p

    with_account(commands.add_parser("sites", help="list the sites")).set_defaults(func=_sites)

    publish = with_account(commands.add_parser("publish", help="publish a site, or every site"))
    which = publish.add_mutually_exclusive_group(required=True)
    which.add_argument("site", nargs="?")
    which.add_argument("--all", action="store_true")
    publish.set_defaults(func=_publish)

    reset = with_account(commands.add_parser("reset-password", help="a new password for someone locked out"))
    reset.add_argument("--email", required=True)
    reset.set_defaults(func=_reset_password)

    two_step = commands.add_parser("reset-two-step", help="turn off two-step sign-in for someone locked out")
    two_step.add_argument("--email", required=True)
    two_step.set_defaults(func=_reset_two_step)

    template = commands.add_parser("template", help="templates")
    template_commands = template.add_subparsers(dest="template_command", required=True)
    install = with_account(template_commands.add_parser("install", help="install a template from a zip"))
    install.add_argument("zip")
    install.set_defaults(func=_template_install)

    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
