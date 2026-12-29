"""T7: every fact row joins to every dimension (no orphan keys)."""

from __future__ import annotations

import pytest

FACT_DIMS = {
    "dw.fact_hrrp": [("hospital_key", "dw.dim_hospital"), ("measure_key", "dw.dim_measure"), ("period_key", "dw.dim_period")],
    "dw.dim_hospital": [("health_system_key", "dw.dim_health_system")],
    "dw.fact_unplanned_visit": [("hospital_key", "dw.dim_hospital"), ("measure_key", "dw.dim_measure"), ("period_key", "dw.dim_period")],
    "dw.fact_hrrp_penalty": [("hospital_key", "dw.dim_hospital")],
    "dw.fact_hrrp_penalty_measure": [("hospital_key", "dw.dim_hospital"), ("measure_key", "dw.dim_measure")],
    "dw.fact_hcahps": [("hospital_key", "dw.dim_hospital"), ("measure_key", "dw.dim_measure"), ("period_key", "dw.dim_period")],
    "dw.fact_mspb": [("hospital_key", "dw.dim_hospital"), ("measure_key", "dw.dim_measure"), ("period_key", "dw.dim_period")],
}


@pytest.mark.parametrize("fact", sorted(FACT_DIMS))
def test_t07_no_orphan_keys(db, fact):
    if not db.exists(fact):
        pytest.skip(f"{fact} not built yet")
    assert db.scalar(f"SELECT COUNT(*) FROM {fact}") > 0, f"{fact} is empty"
    for col, dim in FACT_DIMS[fact]:
        nulls = db.scalar(f"SELECT COUNT(*) FROM {fact} WHERE {col} IS NULL")
        orphans = db.scalar(f"SELECT COUNT(*) FROM {fact} f LEFT JOIN {dim} d ON d.{col} = f.{col} WHERE d.{col} IS NULL")
        assert nulls == 0 and orphans == 0, f"{fact}.{col}: {nulls} NULL, {orphans} orphan rows against {dim}"
