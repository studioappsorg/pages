"""Command line: `publishstudio serve | migrate | version`."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .config import Settings
from .db import migrate


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    print(f"PublishStudio {__version__} — data in {Settings.from_env().data_dir}", flush=True)
    uvicorn.run(
        "publishstudio.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )
    return 0


def _migrate(_: argparse.Namespace) -> int:
    applied = migrate(Settings.from_env())
    print("\n".join(applied) if applied else "Already up to date.")
    return 0


def _version(_: argparse.Namespace) -> int:
    print(__version__)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="publishstudio", description="PublishStudio")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8040)
    serve.set_defaults(func=_serve)

    commands.add_parser("migrate", help="bring the databases up to date").set_defaults(func=_migrate)
    commands.add_parser("version", help="print the version").set_defaults(func=_version)

    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
