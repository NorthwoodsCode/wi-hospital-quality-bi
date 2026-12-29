"""T4: natural keys are unique in every stg and dw table."""

from __future__ import annotations

import pytest

STG_KEYS = {
    "hgi": ["facility_id"],
    "hrrp": ["facility_id", "measure_id", "program_fy"],
    "unplanned": ["facility_id", "measure_id"],
    "footnotes": ["footnote_code"],
}
DW_KEYS = {
    "dw.dim_hospital": ["facility_id"],
    "dw.dim_health_system": ["health_system_name"],
    "dw.dim_measure": ["measure_id"],
    "dw.dim_period": ["start_date", "end_date"],
    "dw.fact_hrrp": ["hospital_key", "measure_key", "program_fy"],
    "dw.fact_unplanned_visit": ["hospital_key", "measure_key", "period_key"],
    "dw.dim_footnote": ["footnote_code"],
}


def _dupes(db, table: str, cols: list[str]) -> int:
    return db.scalar(f"SELECT COUNT(*) FROM (SELECT {', '.join(cols)} FROM {table} GROUP BY {', '.join(cols)} HAVING COUNT(*) > 1) d")


def test_t04_stg_natural_keys_unique(db, staged_keys):
    assert staged_keys, "no staged datasets"
    for key in staged_keys:
        assert db.scalar(f"SELECT COUNT(*) FROM stg.[{key}]") > 0, f"stg.{key} is empty"
        dupes = _dupes(db, f"stg.[{key}]", STG_KEYS[key])
        assert dupes == 0, f"stg.{key}: {dupes} duplicated natural keys ({STG_KEYS[key]})"


def test_t04_stg_reject_row_numbers_unique(db, staged_keys):
    for key in staged_keys:
        assert _dupes(db, f"stg.[reject_{key}]", ["_row_num"]) == 0


@pytest.mark.parametrize("table", sorted(DW_KEYS))
def test_t04_dw_natural_keys_unique(db, table):
    if not db.exists(table):
        pytest.skip(f"{table} not built yet")
    dupes = _dupes(db, table, DW_KEYS[table])
    assert dupes == 0, f"{table}: {dupes} duplicated natural keys ({DW_KEYS[table]})"
