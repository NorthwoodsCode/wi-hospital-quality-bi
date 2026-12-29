"""Command-line entry point: python -m hqbi <command>."""

from __future__ import annotations

import argparse

from hqbi import __version__

COMMANDS = ("ingest", "profile", "load", "transform", "export", "findings", "fixtures", "wait-db")


def _not_yet(phase: int):
    def run(_args: argparse.Namespace) -> int:
        raise SystemExit(f"not implemented until Phase {phase} (BUILD_SPEC §12)")

    return run


def cmd_wait_db(args: argparse.Namespace) -> int:
    from hqbi.db import wait_for_db

    wait_for_db(timeout_s=args.timeout)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hqbi", description="Pipeline glue for wi-hospital-quality-bi.")
    parser.add_argument("--version", action="version", version=f"hqbi {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("wait-db", help="block until SQL Server accepts connections")
    p.add_argument("--timeout", type=int, default=180, help="seconds to wait (default 180)")
    p.set_defaults(func=cmd_wait_db)

    for name, phase in (("ingest", 1), ("profile", 1), ("load", 2), ("transform", 2),
                        ("fixtures", 2), ("export", 4), ("findings", 4)):
        sub.add_parser(name, help=f"Phase {phase}").set_defaults(func=_not_yet(phase))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args) or 0
