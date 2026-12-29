"""T11 (warn): excess readmission ratios within 0.5 to 2.0; penalty factors between 0.97 and 1.0 (Phase 6)."""

from __future__ import annotations

import warnings

import pytest


@pytest.mark.warn
def test_t11_ratios_within_sanity_band(db):
    if not db.exists("dw.fact_hrrp"):
        pytest.skip("dw not built yet")
    rows = db.rows("SELECT h.facility_id, h.state, m.condition_code, f.excess_readmission_ratio FROM dw.fact_hrrp f "
                   "JOIN dw.dim_hospital h ON h.hospital_key = f.hospital_key JOIN dw.dim_measure m ON m.measure_key = f.measure_key "
                   "WHERE f.excess_readmission_ratio NOT BETWEEN 0.5 AND 2.0 ORDER BY f.excess_readmission_ratio")
    if rows:
        warnings.warn(f"T11: {len(rows)} ratio(s) outside 0.5..2.0: " + "; ".join(f"{a} {b} {c} {d}" for a, b, c, d in rows[:10]), stacklevel=1)
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp WHERE excess_readmission_ratio <= 0") == 0


@pytest.mark.warn
def test_t11_penalty_factor_band(db):
    if not db.exists("dw.fact_hrrp_penalty"):
        pytest.skip("penalty facts arrive in Phase 6")
    bad = db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty WHERE payment_adjustment_factor NOT BETWEEN 0.97 AND 1.0")
    if bad:
        warnings.warn(f"T11: {bad} payment adjustment factor(s) outside 0.97..1.0", stacklevel=1)
    # hard floor: a factor above 1.0 (a bonus) or at or below zero is not an HRRP payment adjustment factor (M6)
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty WHERE payment_adjustment_factor > 1.0 OR payment_adjustment_factor <= 0") == 0
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty WHERE penalty_pct <> CAST((1 - payment_adjustment_factor) * 100 AS DECIMAL(5,3))") == 0
