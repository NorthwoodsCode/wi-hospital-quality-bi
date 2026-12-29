"""Run one catalog query (sql/queries/Qnn_<slug>.sql) standalone and print its result sets (BUILD_SPEC §9, §17).

The query files declare their parameters at the top and take no arguments; to change one, edit the DECLARE line.
A file is split on GO like the transform runner, every batch is executed in order and each batch that returns
rows is printed as a plain text table.
"""

from __future__ import annotations

import re
from pathlib import Path

from hqbi import db
from hqbi.config import SQL_DIR
from hqbi.run_sql import split_batches

QUERIES_DIR = SQL_DIR / "queries"
ID_RE = re.compile(r"^[Qq](\d{2})$")


def available() -> list[Path]:
    return sorted(QUERIES_DIR.glob("Q*.sql"))


def resolve_query(name: str) -> Path:
    """'Q08', 'q08', 'Q08_robust_outliers.sql' or a path to a .sql file; anything else lists the catalog and stops."""
    direct = Path(name)
    if direct.suffix.lower() == ".sql" and direct.is_file():
        return direct
    if direct.name == name and direct.suffix.lower() == ".sql" and (QUERIES_DIR / name).is_file():   # a bare catalog file name
        return QUERIES_DIR / name
    m = ID_RE.match(name.strip())
    if m:
        hits = [p for p in available() if p.name.startswith(f"Q{m.group(1)}_")]
        if len(hits) == 1:
            return hits[0]
    ids = ", ".join(p.name.split("_", 1)[0] for p in available())
    raise SystemExit(f"no catalog query matches {name!r}; the catalog holds {ids} (see sql/queries/)")


def run_query(path: Path) -> list[tuple[list[str], list[tuple]]]:
    """Every result set the file produces, as (column names, rows), in order."""
    results: list[tuple[list[str], list[tuple]]] = []
    with db.connect() as conn:
        cur = conn.cursor()
        for batch in split_batches(path.read_text(encoding="utf-8")):
            cur.execute(batch)
            if cur.description:
                results.append(([d[0] for d in cur.description], cur.fetchall()))
    return results


def format_table(columns: list[str], rows: list[tuple], max_width: int = 40) -> str:
    cells = [[("" if v is None else str(v))[:max_width] for v in row] for row in rows]
    widths = [max(len(c), *(len(r[i]) for r in cells)) if cells else len(c) for i, c in enumerate(columns)]
    line = " | ".join(c.ljust(w) for c, w in zip(columns, widths))
    rule = "-+-".join("-" * w for w in widths)
    body = [" | ".join(v.ljust(w) for v, w in zip(r, widths)) for r in cells]
    return "\n".join([line, rule, *body])


def print_query(name: str, limit: int | None = None) -> int:
    path = resolve_query(name)
    header = next((ln[3:].strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.startswith("-- Q")), path.name)
    print(f"{path.relative_to(SQL_DIR.parent) if path.is_relative_to(SQL_DIR.parent) else path}: {header}")
    for columns, rows in run_query(path):
        shown = rows if limit is None else rows[:limit]
        print()
        print(format_table(columns, shown))
        more = f", first {len(shown)} shown" if limit is not None and len(rows) > limit else ""
        print(f"({len(rows)} row{'s' if len(rows) != 1 else ''}{more})")
    return 0
