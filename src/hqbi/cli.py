"""Command-line entry point: python -m hqbi <command>."""

from __future__ import annotations

import argparse

from hqbi import __version__

COMMANDS = ("ingest", "profile", "load", "transform", "export", "findings", "fixtures", "query", "preview", "screenshots", "media", "wait-db")


def cmd_wait_db(args: argparse.Namespace) -> int:
    from hqbi.db import wait_for_db

    wait_for_db(timeout_s=args.timeout)
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    from hqbi.catalog import ingest

    ingest(keys=args.keys or None, force=args.force)
    return 0


def cmd_profile(_args: argparse.Namespace) -> int:
    from hqbi.profile import write_profile

    write_profile()
    return 0


def cmd_load(args: argparse.Namespace) -> int:
    from hqbi.land import load

    load(keys=args.keys or None)
    return 0


def cmd_transform(_args: argparse.Namespace) -> int:
    from hqbi.transform import transform

    transform()
    return 0


def cmd_fixtures(_args: argparse.Namespace) -> int:
    from hqbi.fixtures import make_fixtures

    make_fixtures()
    return 0


def cmd_seedmap(args: argparse.Namespace) -> int:
    from pathlib import Path

    from hqbi.seedmap import DEFAULT_WORKSHEET, apply_worksheet, build_seed_map, build_worksheet

    if args.worksheet is not None:
        build_worksheet(Path(args.worksheet) if args.worksheet else DEFAULT_WORKSHEET)
        return 0
    if args.apply_worksheet is not None:
        apply_worksheet(Path(args.apply_worksheet) if args.apply_worksheet else DEFAULT_WORKSHEET)
        return 0
    _rows, changed = build_seed_map(write=not args.check, force=args.force)
    return 1 if (args.check and changed) else 0


def cmd_export(args: argparse.Namespace) -> int:
    from pathlib import Path

    from hqbi.config import EXPORTS_DIR
    from hqbi.export import export

    export(Path(args.dest) if args.dest else EXPORTS_DIR)
    return 0


def cmd_findings(_args: argparse.Namespace) -> int:
    from hqbi.findings import write_findings

    write_findings()
    return 0


def cmd_preview(_args: argparse.Namespace) -> int:
    from hqbi.preview import write_preview

    write_preview()
    return 0


def cmd_screenshots(args: argparse.Namespace) -> int:
    from hqbi.preview import screenshots

    screenshots(chrome=args.chrome)
    return 0


def cmd_media(args: argparse.Namespace) -> int:
    from hqbi.preview import media

    media(chrome=args.chrome)
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    from hqbi.query import print_query

    return print_query(args.name, limit=args.limit)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hqbi", description="Pipeline glue for wi-hospital-quality-bi.")
    parser.add_argument("--version", action="version", version=f"hqbi {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("wait-db", help="block until SQL Server accepts connections")
    p.add_argument("--timeout", type=int, default=180, help="seconds to wait (default 180)")
    p.set_defaults(func=cmd_wait_db)

    p = sub.add_parser("ingest", help="resolve datasets, download CSVs to data/raw/, write data/manifest.json")
    p.add_argument("keys", nargs="*", help="dataset keys from config/datasets.yml (default: required ones up to settings.pipeline_phase)")
    p.add_argument("--force", action="store_true", help="re-download even if the file exists")
    p.set_defaults(func=cmd_ingest)

    sub.add_parser("profile", help="write docs/DATA_PROFILE.md from the raw files").set_defaults(func=cmd_profile)

    p = sub.add_parser("load", help="land the source CSVs into schema raw (HQBI_SOURCE=raw|fixtures)")
    p.add_argument("keys", nargs="*", help="dataset keys (default: every dataset in the manifest within settings.pipeline_phase)")
    p.set_defaults(func=cmd_load)

    sub.add_parser("transform", help="run sql/20_stg, 30_dw, 40_mart in order and print Q12").set_defaults(func=cmd_transform)
    sub.add_parser("fixtures", help="write real slices of the raw files to data/fixtures/").set_defaults(func=cmd_fixtures)

    p = sub.add_parser("seedmap", help="build data/seed/health_system_map.csv from stg.hgi, the AHRQ linkage file and the overrides")
    p.add_argument("--worksheet", nargs="?", const="", metavar="PATH",
                   help="write (or merge into) the H2 review worksheet, default private/H2_REVIEW.csv, instead of the map")
    p.add_argument("--apply-worksheet", nargs="?", const="", metavar="PATH",
                   help="merge the worksheet's decisions into data/seed/health_system_overrides.csv, then rebuild the map")
    p.add_argument("--check", action="store_true", help="report what would change without writing the file; exit 1 when it would change")
    p.add_argument("--force", action="store_true", help="allow replacing AHRQ matches with 'Unreviewed' when the linkage file is absent")
    p.set_defaults(func=cmd_seedmap)

    p = sub.add_parser("export", help="write every mart.vw_* view to exports/<view>.csv")
    p.add_argument("--dest", help="directory to write to (default exports/)")
    p.set_defaults(func=cmd_export)

    sub.add_parser("findings", help="write docs/FINDINGS.md and the generated README blocks from sql/findings/").set_defaults(func=cmd_findings)

    sub.add_parser("preview", help="write bi/preview/index.html, the rendered dashboard preview, from exports/").set_defaults(func=cmd_preview)
    p = sub.add_parser("screenshots", help="render the preview's three pages to bi/screenshots/ with a headless Chrome")
    p.add_argument("--chrome", help="path to a Chrome or Chromium binary (default: the first found on PATH)")
    p.set_defaults(func=cmd_screenshots)
    p = sub.add_parser("media", help="render docs/media/*.html (social preview card, architecture slide) to PNG with a headless Chrome")
    p.add_argument("--chrome", help="path to a Chrome or Chromium binary (default: the first one found)")
    p.set_defaults(func=cmd_media)

    p = sub.add_parser("query", help="run one catalog query standalone and print its result sets (Q08, or a .sql path)")
    p.add_argument("name", help="catalog id such as Q08, a file name in sql/queries/, or a path to a .sql file")
    p.add_argument("--limit", type=int, default=None, help="print at most this many rows per result set")
    p.set_defaults(func=cmd_query)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args) or 0
