"""T10: every file in sql/queries/ executes standalone and returns at least one row (on fixtures too)."""

from __future__ import annotations

import pytest

from hqbi import db
from hqbi.config import SQL_DIR
from hqbi.run_sql import split_batches

QUERY_FILES = sorted((SQL_DIR / "queries").glob("Q*.sql"))
FINDING_FILES = sorted((SQL_DIR / "findings").glob("F*.sql"))


@pytest.mark.parametrize("path", QUERY_FILES, ids=[p.name for p in QUERY_FILES])
def test_t10_query_runs_and_returns_rows(path):
    text = path.read_text(encoding="utf-8")
    assert text.lstrip().startswith("--"), f"{path.name}: header comment missing (question, technique, grain, caveats)"
    with db.connect() as conn:
        cur = conn.cursor()
        rows = []
        for batch in split_batches(text):
            cur.execute(batch)
            if cur.description:
                rows = cur.fetchall()
    assert rows, f"{path.name} returned no rows"


def test_t10_catalog_is_complete():
    names = [p.name for p in QUERY_FILES]
    assert names[:1] == ["Q01_state_rank.sql"] and "Q12_reconciliation.sql" in names
    assert len(names) >= 9, names


@pytest.mark.parametrize("path", FINDING_FILES, ids=[p.name for p in FINDING_FILES])
def test_findings_queries_run(path):
    """Findings SQL must also run on fixtures; a finding may legitimately return no rows (for example no outliers)."""
    from hqbi.findings import parse_directives

    text = path.read_text(encoding="utf-8")
    assert "title" in parse_directives(text), f"{path.name}: '-- title:' missing"
    with db.connect() as conn:
        cur = conn.cursor()
        for batch in split_batches(text):
            cur.execute(batch)
            if cur.description:
                cur.fetchall()
