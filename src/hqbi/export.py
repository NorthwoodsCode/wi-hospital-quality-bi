"""Export every mart view to exports/<view>.csv (BUILD_SPEC §10.1): flat, deterministic, committed.

Rows are ordered by every column so two runs over the same data write identical bytes. Values are rendered
plainly: NULL as empty, bits as 1/0, dates as ISO, timestamps as UTC ISO with a Z. Text columns are always
quoted, so a CCN such as "520002" or "010008" is read as text by BI tools and spreadsheets and keeps its leading
zeros; numbers, dates and bits are unquoted. Only views named vw_* are exported; scope_* are helpers.
"""

from __future__ import annotations

import csv
import hashlib
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from hqbi import db
from hqbi.config import EXPORTS_DIR


def list_views(conn) -> list[str]:
    cur = conn.cursor()
    cur.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.VIEWS WHERE TABLE_SCHEMA = 'mart' AND TABLE_NAME LIKE 'vw[_]%' ORDER BY TABLE_NAME")
    return [r[0] for r in cur.fetchall()]


def render(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, datetime):
        return value.replace(microsecond=0).isoformat() + "Z"
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        return repr(value)
    return str(value).strip()


TEXT_TYPES = {"char", "nchar", "varchar", "nvarchar", "text", "ntext"}


def csv_field(value, is_text: bool) -> str:
    s = render(value)
    if value is None:
        return ""
    if is_text:
        return '"' + s.replace('"', '""') + '"'
    return s


def export_view(conn, view: str, dest: Path) -> int:
    cur = conn.cursor()
    cur.execute("SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'mart' AND TABLE_NAME = %s ORDER BY ORDINAL_POSITION", (view,))
    meta = cur.fetchall()
    columns = [r[0] for r in meta]
    is_text = [r[1].lower() in TEXT_TYPES for r in meta]
    order = ", ".join(str(i) for i in range(1, len(columns) + 1))
    cur.execute(f"SELECT * FROM mart.[{view}] ORDER BY {order}")
    rows = cur.fetchall()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="") as fh:
        fh.write(",".join(columns) + "\n")
        for r in rows:
            fh.write(",".join(csv_field(v, t) for v, t in zip(r, is_text)) + "\n")
    return len(rows)


def export(dest_dir: Path = EXPORTS_DIR, verbose: bool = True) -> dict[str, int]:
    counts: dict[str, int] = {}
    with db.connect() as conn:
        views = list_views(conn)
        if not views:
            raise SystemExit("no mart.vw_* views found; run `make transform` first")
        for view in views:
            n = export_view(conn, view, dest_dir / f"{view}.csv")
            counts[view] = n
            if verbose:
                print(f"exports/{view}.csv  {n:>6,} rows")
    return counts


def file_hash(path: Path, ignore_columns: tuple[str, ...] = ()) -> str:
    """sha256 of a CSV with the named columns removed (T12 ignores the load timestamp)."""
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        keep = [i for i, c in enumerate(header) if c not in ignore_columns]
        h = hashlib.sha256()
        h.update(",".join(header[i] for i in keep).encode())
        for row in reader:
            h.update(("\n" + ",".join(row[i] for i in keep)).encode())
    return h.hexdigest()
