"""T2: every facility_id in stg (and dw) matches ^[0-9A-Z]{6}$; none shorter than 6."""

from __future__ import annotations

import pytest

SIX = "[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]"


def _tables(db, schema: str) -> list[str]:
    return [r[0] for r in db.rows(
        "SELECT TABLE_SCHEMA + '.' + TABLE_NAME FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = :s AND COLUMN_NAME = 'facility_id' AND TABLE_NAME NOT LIKE 'reject%' ORDER BY 1", s=schema)]


@pytest.mark.parametrize("schema", ["stg", "dw"])
def test_t02_facility_id_shape(db, schema):
    tables = _tables(db, schema)
    if schema == "dw" and not tables:
        pytest.skip("dw arrives with Phase 3")
    assert tables, f"no {schema} table has a facility_id column"
    for t in tables:
        assert db.scalar(f"SELECT COUNT(*) FROM {t}") > 0, f"{t} is empty"
        bad = db.scalar(f"SELECT COUNT(*) FROM {t} WHERE facility_id IS NULL OR LEN(facility_id) <> 6 "
                        f"OR facility_id NOT LIKE '{SIX}' COLLATE Latin1_General_BIN")
        assert bad == 0, f"{t}: {bad} facility_id values are not six characters of 0-9A-Z"
