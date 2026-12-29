"""T5: raw = stg + rejects and stg = dw + rejects for every source."""

from __future__ import annotations

import pytest


def test_t05_raw_equals_stg_plus_rejects(db, staged_keys, source_manifest):
    assert staged_keys, "no staged datasets"
    for key in staged_keys:
        raw = db.scalar(f"SELECT COUNT(*) FROM raw.[{key}]")
        stg = db.scalar(f"SELECT COUNT(*) FROM stg.[{key}]")
        assert raw > 0 and stg > 0, f"{key}: raw {raw}, stg {stg}"
        rej = db.scalar(f"SELECT COUNT(*) FROM stg.[reject_{key}]")
        assert raw == source_manifest["datasets"][key]["rows"], f"raw.{key}: {raw} rows landed, manifest says {source_manifest['datasets'][key]['rows']}"
        assert raw == stg + rej, f"{key}: raw {raw} <> stg {stg} + rejects {rej}"
        overlap = db.scalar(f"SELECT COUNT(*) FROM stg.[{key}] s JOIN stg.[reject_{key}] r ON r._row_num = s._row_num")
        assert overlap == 0, f"{key}: {overlap} rows are both staged and rejected"


def test_t05_stg_equals_dw_plus_rejects(db):
    if not db.exists("dw.fact_hrrp"):
        pytest.skip("dw not built yet")
    stg_h = db.scalar("SELECT COUNT(*) FROM stg.hgi")
    dim_h = db.scalar("SELECT COUNT(*) FROM dw.dim_hospital")
    assert stg_h == dim_h, f"stg.hgi {stg_h} <> dw.dim_hospital {dim_h}"
    stg = db.scalar("SELECT COUNT(*) FROM stg.hrrp")
    fact = db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp")
    rej = db.scalar("SELECT COUNT(*) FROM dw.reject_fact_hrrp")
    assert stg == fact + rej, f"stg.hrrp {stg} <> fact_hrrp {fact} + rejects {rej}"
    bad_reason = db.scalar("SELECT COUNT(*) FROM dw.reject_fact_hrrp WHERE reject_reason <> 'hospital_not_in_dim'")
    assert bad_reason == 0
