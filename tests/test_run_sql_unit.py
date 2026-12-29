"""The GO batch splitter (documented behaviour, including its limits)."""

from __future__ import annotations

from hqbi.run_sql import split_batches


def test_split_on_go_lines_any_case_and_crlf():
    text = "SELECT 1;\r\nGO\r\nSELECT 2;\r\ngo -- second\r\nSELECT 3;"
    assert split_batches(text) == ["SELECT 1;", "SELECT 2;", "SELECT 3;"]


def test_no_go_is_one_batch_and_blank_batches_vanish():
    assert split_batches("SELECT 1;\nGO\n\nGO\n") == ["SELECT 1;"]


def test_go_inside_a_line_is_not_a_separator():
    assert split_batches("SELECT 'GO' AS word;\nSELECT 2 -- GO\n") == ["SELECT 'GO' AS word;\nSELECT 2 -- GO"]
