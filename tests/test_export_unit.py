"""export.py helpers (no database): field quoting, NULL against empty text, and the hash that ignores a column."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from hqbi.export import csv_field, file_hash, render, split_fields


@pytest.mark.parametrize("value, is_text, expected", [
    ("010008", True, '"010008"'), ("", True, '""'), (None, True, ""), (None, False, ""),
    ('SAY "HI", INC.', True, '"SAY ""HI"", INC."'), ("a,b", True, '"a,b"'),
    (Decimal("0.9812"), False, "0.9812"), (12, False, "12"), (True, False, "1"), (False, False, "0"),
    (date(2026, 1, 26), False, "2026-01-26"), (datetime(2026, 1, 26, 3, 4, 5), False, "2026-01-26T03:04:05Z"),
])
def test_csv_field(value, is_text, expected):
    assert csv_field(value, is_text) == expected


def test_csv_field_refuses_line_breaks():
    with pytest.raises(SystemExit):
        csv_field("two\nlines", True)


def test_render_strips_text():
    assert render("  x  ") == "x"


def test_split_fields_keeps_quotes_and_empty_fields():
    assert split_fields('"a,b",,"",3,"q""q"') == ['"a,b"', "", '""', "3", '"q""q"']
    assert split_fields("") == [""]


def test_file_hash_ignores_named_column_and_sees_null_vs_empty(tmp_path):
    a = tmp_path / "a.csv"; b = tmp_path / "b.csv"; c = tmp_path / "c.csv"
    a.write_text('id,name,loaded_at\n"1","x",2026-01-01T00:00:00Z\n', encoding="utf-8")
    b.write_text('id,name,loaded_at\n"1","x",2026-02-02T00:00:00Z\n', encoding="utf-8")
    c.write_text('id,name,loaded_at\n"1",,2026-01-01T00:00:00Z\n', encoding="utf-8")          # NULL name
    d = tmp_path / "d.csv"
    d.write_text('id,name,loaded_at\n"1","",2026-01-01T00:00:00Z\n', encoding="utf-8")        # empty-string name
    assert file_hash(a, ("loaded_at",)) == file_hash(b, ("loaded_at",))
    assert file_hash(a) != file_hash(b)
    assert file_hash(c, ("loaded_at",)) != file_hash(d, ("loaded_at",))
