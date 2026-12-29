"""T5: raw = stg + rejects and stg = dw + rejects for every source."""

from __future__ import annotations

import pytest


def test_t05_raw_equals_stg_plus_rejects(db, staged_keys, source_manifest, stg_of):
    assert staged_keys, "no staged datasets"
    for key in staged_keys:
        table, pred, rej_pred = stg_of(key)
        _, s_pred, r_pred = stg_of(key, "s.", "r.")
        raw = db.scalar(f"SELECT COUNT(*) FROM raw.[{key}]")
        stg = db.scalar(f"SELECT COUNT(*) FROM stg.[{table}] WHERE {pred}")
        assert raw > 0 and stg > 0, f"{key}: raw {raw}, stg {stg}"
        rej = db.scalar(f"SELECT COUNT(*) FROM stg.[reject_{table}] WHERE {rej_pred}")
        assert raw == source_manifest["datasets"][key]["rows"], f"raw.{key}: {raw} rows landed, manifest says {source_manifest['datasets'][key]['rows']}"
        assert raw == stg + rej, f"{key}: raw {raw} <> stg {stg} + rejects {rej}"
        overlap = db.scalar(f"SELECT COUNT(*) FROM stg.[{table}] s JOIN stg.[reject_{table}] r ON r._row_num = s._row_num "
                            f"WHERE {s_pred} AND {r_pred}")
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
    # every program FY staged is present in the fact, and the identity holds per FY (D58)
    assert db.rows("SELECT DISTINCT program_fy FROM stg.hrrp ORDER BY 1") == db.rows("SELECT DISTINCT program_fy FROM dw.fact_hrrp ORDER BY 1")
    per_fy = db.rows("SELECT s.program_fy, COUNT(*), "
                     "(SELECT COUNT(*) FROM dw.fact_hrrp f WHERE f.program_fy = s.program_fy) + (SELECT COUNT(*) FROM dw.reject_fact_hrrp r WHERE r.program_fy = s.program_fy) "
                     "FROM stg.hrrp s GROUP BY s.program_fy")
    assert all(n == dw for _, n, dw in per_fy), per_fy


def test_t05_stg_equals_dw_plus_rejects_phase5(db):
    if not db.exists("dw.fact_unplanned_visit"):
        pytest.skip("Phase 5 facts not built yet")
    stg = db.scalar("SELECT COUNT(*) FROM stg.unplanned")
    fact = db.scalar("SELECT COUNT(*) FROM dw.fact_unplanned_visit")
    rej = db.scalar("SELECT COUNT(*) FROM dw.reject_fact_unplanned_visit")
    assert stg > 0 and stg == fact + rej, f"stg.unplanned {stg} <> fact_unplanned_visit {fact} + rejects {rej}"
    assert db.scalar("SELECT COUNT(*) FROM dw.reject_fact_unplanned_visit WHERE reject_reason <> 'hospital_not_in_dim'") == 0
    stg_f = db.scalar("SELECT COUNT(*) FROM stg.footnotes")
    dim_f = db.scalar("SELECT COUNT(*) FROM dw.dim_footnote")
    assert stg_f > 0 and stg_f == dim_f, f"stg.footnotes {stg_f} <> dw.dim_footnote {dim_f}"


def test_t05_stg_equals_dw_plus_rejects_phase7(db):
    if not db.exists("dw.fact_hcahps"):
        pytest.skip("Phase 7 facts not built yet")
    for stg_t, fact, rej in (("hcahps", "fact_hcahps", "reject_fact_hcahps"), ("mspb", "fact_mspb", "reject_fact_mspb")):
        s = db.scalar(f"SELECT COUNT(*) FROM stg.{stg_t}")
        f = db.scalar(f"SELECT COUNT(*) FROM dw.{fact}")
        r = db.scalar(f"SELECT COUNT(*) FROM dw.{rej}")
        assert s > 0 and s == f + r, f"stg.{stg_t} {s} <> {fact} {f} + rejects {r}"
        assert db.scalar(f"SELECT COUNT(*) FROM dw.{rej} WHERE reject_reason <> 'hospital_not_in_dim'") == 0


def test_t05_stg_equals_dw_plus_rejects_phase6(db):
    if not db.exists("dw.fact_hrrp_penalty"):
        pytest.skip("Phase 6 facts not built yet")
    stg = db.scalar("SELECT COUNT(*) FROM stg.penalty")
    fact = db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty")
    rej = db.scalar("SELECT COUNT(*) FROM dw.reject_fact_hrrp_penalty")
    assert stg > 0 and stg == fact + rej, f"stg.penalty {stg} <> fact_hrrp_penalty {fact} + rejects {rej}"
    assert db.scalar("SELECT COUNT(*) FROM dw.reject_fact_hrrp_penalty WHERE reject_reason <> 'hospital_not_in_dim'") == 0
    measure_rows = db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure")
    assert measure_rows == 6 * fact, f"fact_hrrp_penalty_measure {measure_rows} <> 6 x {fact}"
    assert db.scalar("SELECT COUNT(*) FROM stg.penalty_measure") == 6 * stg
    # every program FY staged is present in the fact
    assert db.rows("SELECT DISTINCT program_fy FROM stg.penalty ORDER BY 1") == db.rows("SELECT DISTINCT program_fy FROM dw.fact_hrrp_penalty ORDER BY 1")
