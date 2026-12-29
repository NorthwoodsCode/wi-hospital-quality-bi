"""findings.py rendering helpers (no database): number formatting, tables, sentences, README block replacement."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import re

import pytest

from hqbi.config import REPO_ROOT
from hqbi.findings import PLAIN_INT_RE, fmt, parse_directives, render_sentences, render_table, replace_block

COUNT_PREFIXES = ("rows_", "hospitals_", "hospital_", "n_", "count", "pairs", "measures_", "results_", "both_", "interval_", "score_")


@pytest.mark.parametrize("value, column, expected", [
    (2026, "program_fy", "2026"), (2026, "fiscal_year", "2026"), (520002, "hospital_id", "520002"), (29, "footnote_code", "29"),
    (18330, "rows", "18,330"), (143, "hospitals_in_scope", "143"), (Decimal("0.9812"), "ratio", "0.9812"), (Decimal("33.5"), "pct", "33.5"),
    (1234, "rows_with_footnote", "1,234"), (1234, "hospital_condition_pairs", "1,234"), (1234, "rows_not_reported", "1,234"),
    (1234, "both_reported", "1,234"), (1234, "patients_returned", "1,234"), (12345, "zip_code", "12345"), (7, "measure_key", "7"),
    (True, "flag", "yes"), (None, "x", "n/a"), (date(2026, 1, 26), "modified", "2026-01-26"), ("a|b", "text", "a\\|b"),
])
def test_fmt(value, column, expected):
    assert fmt(value, column) == expected


def test_no_count_column_is_named_like_a_label():
    """A count column whose alias ends in _fy/_year/_id/_code/_key/zip would lose its separators (review of Phase 5)."""
    offenders = []
    for path in sorted((REPO_ROOT / "sql" / "findings").glob("F*.sql")):
        for alias in re.findall(r"\bAS\s+\[?([A-Za-z_][A-Za-z0-9_]*)\]?", path.read_text(encoding="utf-8")):
            if PLAIN_INT_RE.search(alias) and alias.lower().startswith(COUNT_PREFIXES):
                offenders.append(f"{path.name}:{alias}")
    assert not offenders, f"rename these count columns so they do not end like a label: {offenders}"


def test_render_table_blank_for_null_and_plain_years():
    lines = render_table(["measure", "program_fy", "rows", "ratio"], [("AMI", 2026, 1730, None)])
    assert lines[2] == "| AMI | 2026 | 1,730 |  |"


def test_render_sentences_and_missing_placeholder():
    lines = render_sentences("{n} hospitals in {state} (FY {program_fy})", ["n", "state", "program_fy"], [(143, "WI", 2026)])
    assert lines[0] == "- 143 hospitals in WI (FY 2026)"
    with pytest.raises(SystemExit):
        render_sentences("{missing}", ["n"], [(1,)])


def test_parse_directives():
    d = parse_directives("-- title: T\n-- template: {a}\n-- readme: yes\nSELECT 1 AS a;")
    assert d == {"title": "T", "template": "{a}", "readme": "yes"}


def test_replace_block_keeps_markers_and_fails_without_them():
    readme = "x\n<!-- hqbi:findings:start -->\nold\n<!-- hqbi:findings:end -->\ny"
    out = replace_block(readme, "findings", ["- new"])
    assert out == "x\n<!-- hqbi:findings:start -->\n- new\n<!-- hqbi:findings:end -->\ny"
    with pytest.raises(SystemExit):
        replace_block("no markers", "findings", ["- new"])
