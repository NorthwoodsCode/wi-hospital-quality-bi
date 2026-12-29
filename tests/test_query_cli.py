"""`hqbi query` (make query Q=Qnn) runs one catalog query standalone and prints its result sets (BUILD_SPEC §9, §17)."""

from __future__ import annotations

import pytest

from hqbi import query
from hqbi.cli import main
from hqbi.config import SQL_DIR


def test_resolve_accepts_id_file_name_and_path():
    by_id = query.resolve_query("Q08")
    assert by_id.name.startswith("Q08_") and by_id.parent == SQL_DIR / "queries"
    assert query.resolve_query("q08") == by_id
    assert query.resolve_query(by_id.name) == by_id
    assert query.resolve_query(str(by_id)) == by_id


def test_resolve_lists_the_catalog_on_a_miss():
    with pytest.raises(SystemExit) as exc:
        query.resolve_query("Q99")
    assert "Q01" in str(exc.value) and "Q12" in str(exc.value) and "Q99" in str(exc.value)


@pytest.mark.parametrize("name", ["/etc/hostname", "../queries/Q08_robust_outliers.sql", "Q08.sql", "Makefile", "sql/queries"])
def test_resolve_runs_only_sql_files(name):
    """Only a catalog id, a bare catalog file name or an existing .sql path is sent to the database."""
    with pytest.raises(SystemExit):
        query.resolve_query(name)


def test_format_table_pads_and_truncates():
    text = query.format_table(["a", "bb"], [(1, None), ("x" * 50, 2.5)], max_width=10)
    lines = text.splitlines()
    assert lines[0].startswith("a ") and "bb" in lines[0] and set(lines[1]) <= {"-", "+"}
    assert lines[2].split(" | ")[1].strip() == "" and len(lines[3].split(" | ")[0]) == 10


def test_query_command_prints_q12_result(capsys):
    assert main(["query", "Q12", "--limit", "3"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("sql/queries/Q12_reconciliation.sql: Q12")
    assert "source" in out.splitlines()[2] and "rows, first 3 shown)" in out
