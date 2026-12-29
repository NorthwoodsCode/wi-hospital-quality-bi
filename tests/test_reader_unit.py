"""reader.py: the declared layouts read a plain CSV and a workbook-tab export the same way.

The texts below are synthetic unit-test edge cases (BUILD_SPEC §0 rule 5): three made-up rows that exercise a
title line, padded headers, a quoted thousands-separated number, a trailing empty column and a trailer line.
"""

from __future__ import annotations

import pytest

from hqbi.reader import layout_of, read_header, read_rows, read_table

TSV = (
    "FY 2099 Final Rule: Test Data\t\t\t\n"
    "Hospital CCN\t  Payment adjustment factor \tCount\t\n"
    "010001\t0.9996\t\"1,110\"\t\n"
    "010005\t1.0000\t.\t\n"
    "End of worksheet\t\t\t\n"
    "\t\t\t\n"
)
LAYOUT = {"format": "tsv", "header_row": 1, "stop_at_first_cell": "End of worksheet", "strip_headers": True, "drop_blank_columns": True}


def test_default_layout_is_plain_csv(tmp_path):
    p = tmp_path / "a.csv"
    p.write_bytes(b'\xef\xbb\xbf"Facility ID","Score"\r\n"010001","1.2"\r\n"010002"\r\n')
    header, rows = read_table(p)
    assert header == ["Facility ID", "Score"]
    assert rows == [["010001", "1.2"], ["010002"]]          # ragged rows are passed through, the loader decides


def test_workbook_export_layout(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text(TSV, encoding="utf-8")
    header, rows = read_table(p, LAYOUT)
    assert header == ["Hospital CCN", "Payment adjustment factor", "Count"]
    assert rows == [["010001", "0.9996", "1,110"], ["010005", "1.0000", "."]]   # stops at the trailer, drops the blank column
    assert read_header(p, LAYOUT) == header


def test_workbook_layout_keeps_ragged_rows_visible(tmp_path):
    """A short row, an empty line and a long row pass through unpadded, so csv_shape, the loader and the
    profiler see them; only the cell under the blank header is removed."""
    from hqbi.catalog import csv_shape

    p = tmp_path / "r.txt"
    p.write_text("Title\t\t\n" "A\tB\t\n" "1\t2\t\n" "3\n" "\n" "4\t5\t6\t7\n" "End of worksheet\t\t\n", encoding="utf-8")
    header, rows = read_table(p, LAYOUT)
    assert header == ["A", "B"]
    assert rows == [["1", "2"], ["3"], [], ["4", "5", "7"]]
    assert csv_shape(p, LAYOUT) == (["A", "B"], 4, 3)


def test_layout_validation():
    assert layout_of(None)["format"] == "csv"
    with pytest.raises(SystemExit, match="unknown layout key"):
        layout_of({"delimiter": ";"})
    with pytest.raises(SystemExit, match="format"):
        layout_of({"format": "xlsx"})


def test_empty_file_fails(tmp_path):
    p = tmp_path / "e.csv"
    p.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit, match="empty file"):
        list(read_rows(p))
