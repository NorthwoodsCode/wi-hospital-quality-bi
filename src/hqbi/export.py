"""Export every mart view to exports/<view>.csv (BUILD_SPEC §10.1): flat, deterministic, committed.

Rows are ordered by every column so two runs over the same data write identical bytes. Values are rendered
plainly: NULL as empty, bits as 1/0, dates as ISO, timestamps as UTC ISO with a Z. Text columns are always
quoted, so a CCN such as "520002" or "010008" is read as text by BI tools and spreadsheets and keeps its leading
zeros; numbers, dates and bits are unquoted. Only views named vw_* are exported; scope_* are helpers.
"""

from __future__ import annotations

import csv
import hashlib
import re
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
    """One CSV field: NULL is an empty unquoted field, text is always quoted (an empty string is ""), the rest
    is written plainly. Text with a line break is refused: every record must be one physical line, which is
    what lets file_hash tell NULL from an empty string by looking at the raw line."""
    s = render(value)
    if value is None:
        return ""
    if is_text:
        if "\n" in s or "\r" in s:
            raise SystemExit(f"export: a text value contains a line break and cannot be written as one CSV line: {s[:60]!r}")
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


FIELD_RE = re.compile(r'"(?:[^"]|"")*"|[^,]*')


def split_fields(line: str) -> list[str]:
    """The raw fields of one CSV line, quotes kept, so "" (empty text) and an empty field (NULL) stay distinct.
    Valid because export_view writes one record per line (csv_field refuses embedded line breaks)."""
    fields, pos = [], 0
    while True:
        m = FIELD_RE.match(line, pos)
        fields.append(m.group(0))
        pos = m.end()
        if pos >= len(line):
            return fields
        pos += 1   # the comma


def file_hash(path: Path, ignore_columns: tuple[str, ...] = ()) -> str:
    """sha256 of a CSV with the named columns removed (T12 ignores the load timestamp), over the raw field text."""
    h = hashlib.sha256()
    with path.open("r", encoding="utf-8", newline="") as fh:
        lines = fh.read().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    header = split_fields(lines[0])
    keep = [i for i, c in enumerate(header) if c.strip('"') not in ignore_columns]
    h.update(",".join(header[i] for i in keep).encode())
    for line in lines[1:]:
        fields = split_fields(line)
        if len(fields) != len(header):
            raise SystemExit(f"{path.name}: a line has {len(fields)} fields, the header has {len(header)}")
        h.update(("\n" + ",".join(fields[i] for i in keep)).encode())
    return h.hexdigest()
