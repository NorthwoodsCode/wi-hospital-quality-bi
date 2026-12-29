"""Run the project's SQL files in lexical order (BUILD_SPEC §15): batches split on GO, fail loudly.

The batch separator is a line holding only GO (any case, optional trailing -- comment). The split is
line-based: a GO on its own line inside a string literal or a block comment would also split, and the
repeat form `GO 5` is not supported. Project SQL never does either."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from hqbi.config import SQL_DIR

GO_RE = re.compile(r"^\s*GO\s*(?:--.*)?$", re.IGNORECASE | re.MULTILINE)
TRANSFORM_DIRS = ("20_stg", "30_dw", "40_mart")   # 10_raw is executed by the loader


def split_batches(text: str) -> list[str]:
    return [b.strip() for b in GO_RE.split(text) if b and b.strip()]


def run_file(conn, path: Path, verbose: bool = True) -> int:
    """Execute every batch of one file on an autocommit connection; return the batch count."""
    batches = split_batches(path.read_text(encoding="utf-8"))
    cur = conn.cursor()
    for i, batch in enumerate(batches, 1):
        try:
            cur.execute(batch)
        except Exception as exc:  # noqa: BLE001 - surfaced as a clear failure
            first = str(exc).splitlines()[0] if str(exc) else repr(exc)
            raise SystemExit(f"{path.relative_to(SQL_DIR.parent)} batch {i}/{len(batches)} failed: {first}") from exc
    if verbose:
        print(f"  ran {path.relative_to(SQL_DIR.parent)} ({len(batches)} batch{'es' if len(batches) != 1 else ''})")
    return len(batches)


def run_dir(conn, directory: Path) -> int:
    n = 0
    for path in sorted(directory.glob("*.sql")):
        n += run_file(conn, path)
    return n
