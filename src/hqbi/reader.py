"""Read a source table as a header plus rows of strings, under a declared layout (BUILD_SPEC §5).

Every CMS Provider Data Catalog file is a plain CSV: header on the first line, one record per line. The
IPPS supplemental files (Phase 6) arrive as tab-delimited exports of a workbook tab: a title line, then the
header, then the records, then a trailer line 'End of worksheet', and a trailing empty column. A dataset's
`layout` in config/datasets.yml (copied into data/manifest.json by `hqbi ingest`) names those differences, so
the loader, the profiler, the fixtures writer and the tests all read a file the same way. Values are never
changed here: cells stay as written (staging trims and types them); only header cells may be stripped and
blank-headed columns dropped, because a column name has to be usable.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterator

DEFAULT_LAYOUT: dict = {
    "format": "csv",                 # csv | tsv
    "header_row": 0,                 # 0-based physical row that holds the header
    "stop_at_first_cell": None,      # reading stops at the first row whose first cell equals this (trailer)
    "strip_headers": False,          # strip whitespace around header cells
    "drop_blank_columns": False,     # drop columns whose header is empty after stripping
}
DELIMITERS = {"csv": ",", "tsv": "\t"}


def layout_of(layout: dict | None) -> dict:
    merged = dict(DEFAULT_LAYOUT)
    for k, v in (layout or {}).items():
        if k not in DEFAULT_LAYOUT:
            raise SystemExit(f"unknown layout key {k!r}; known: {sorted(DEFAULT_LAYOUT)}")
        merged[k] = v
    if merged["format"] not in DELIMITERS:
        raise SystemExit(f"layout.format must be one of {sorted(DELIMITERS)}, not {merged['format']!r}")
    return merged


def read_rows(path: Path, layout: dict | None = None) -> Iterator[list[str]]:
    """Yield the header first, then every data row, as lists of strings. Rows keep their original width
    except that the cells under blank-headed columns are removed when the layout says so; a short, long or
    empty row stays short, long or empty, so the loader and the profiler can see it (never padded)."""
    lay = layout_of(layout)
    delimiter = DELIMITERS[lay["format"]]
    header_row = int(lay["header_row"])
    stop = lay["stop_at_first_cell"]
    drop: set[int] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, delimiter=delimiter)
        seen_header = False
        for i, row in enumerate(reader):
            if i < header_row:
                continue
            if i == header_row:
                header = [c.strip() if lay["strip_headers"] else c for c in row]
                if lay["drop_blank_columns"]:
                    drop = {k for k, c in enumerate(header) if c.strip() == ""}
                    header = [c for k, c in enumerate(header) if k not in drop]
                if not header:
                    raise SystemExit(f"{path}: header row {header_row} is empty")
                seen_header = True
                yield header
                continue
            if stop is not None and row and row[0].strip() == stop:
                return
            if drop:
                row = [c for k, c in enumerate(row) if k not in drop]
            yield row
        if not seen_header:
            raise SystemExit(f"{path}: empty file, no header row")


def read_header(path: Path, layout: dict | None = None) -> list[str]:
    return next(read_rows(path, layout))


def read_table(path: Path, layout: dict | None = None) -> tuple[list[str], list[list[str]]]:
    it = read_rows(path, layout)
    header = next(it)
    return header, list(it)
