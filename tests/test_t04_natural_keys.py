"""T4: natural keys are unique in every stg and dw table."""

from __future__ import annotations

import pytest

STG_KEYS = {   # by stg table (the payment adjustment files share stg.penalty and the HRRP files stg.hrrp, see conftest.stg_location)
    "hgi": ["facility_id"],
    "hrrp": ["facility_id", "measure_id", "program_fy"],
    "unplanned": ["facility_id", "measure_id"],
    "footnotes": ["footnote_code"],
    "penalty": ["facility_id", "program_fy"],
    "hcahps": ["facility_id", "measure_id"],
    "mspb": ["facility_id", "measure_id"],
}
DW_KEYS = {
    "dw.dim_hospital": ["facility_id"],
    "dw.dim_health_system": ["health_system_name"],
    "dw.dim_measure": ["measure_id"],
    "dw.dim_period": ["start_date", "end_date"],
    "dw.fact_hrrp": ["hospital_key", "measure_key", "program_fy"],
    "dw.fact_unplanned_visit": ["hospital_key", "measure_key", "period_key"],
    "dw.dim_footnote": ["footnote_code"],
    "dw.fact_hrrp_penalty": ["hospital_key", "program_fy"],
    "dw.fact_hrrp_penalty_measure": ["hospital_key", "measure_key", "program_fy"],
    "dw.fact_hcahps": ["hospital_key", "measure_key", "period_key"],
    "dw.fact_mspb": ["hospital_key", "measure_key", "period_key"],
}


def _dupes(db, table: str, cols: list[str], where: str = "1 = 1") -> int:
    return db.scalar(f"SELECT COUNT(*) FROM (SELECT {', '.join(cols)} FROM {table} WHERE {where} GROUP BY {', '.join(cols)} HAVING COUNT(*) > 1) d")


def test_t04_stg_natural_keys_unique(db, staged_keys, stg_of):
    assert staged_keys, "no staged datasets"
    for key in staged_keys:
        table, pred, _ = stg_of(key)
        assert db.scalar(f"SELECT COUNT(*) FROM stg.[{table}] WHERE {pred}") > 0, f"stg.{table} ({key}) is empty"
        dupes = _dupes(db, f"stg.[{table}]", STG_KEYS[table], pred)
        assert dupes == 0, f"stg.{table} ({key}): {dupes} duplicated natural keys ({STG_KEYS[table]})"


def test_t04_stg_reject_row_numbers_unique(db, staged_keys, stg_of):
    """Within one raw file a rejected row number is unique (a shared table's rejects are split by _source_file)."""
    for key in staged_keys:
        table, _, rej_pred = stg_of(key)
        assert _dupes(db, f"stg.[reject_{table}]", ["_row_num"], rej_pred) == 0


@pytest.mark.parametrize("table", sorted(DW_KEYS))
def test_t04_dw_natural_keys_unique(db, table):
    if not db.exists(table):
        pytest.skip(f"{table} not built yet")
    dupes = _dupes(db, table, DW_KEYS[table])
    assert dupes == 0, f"{table}: {dupes} duplicated natural keys ({DW_KEYS[table]})"
