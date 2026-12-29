"""T14 (fail): a payment adjustment factor and an excess readmission ratio never share a row unless program_fy
matches (BUILD_SPEC M7). Checked on the one view that joins the two, and structurally on every mart view."""

from __future__ import annotations

import pytest

VIEWS_ALLOWED_TO_JOIN = {"vw_penalty_measure"}   # the only view that may carry both; its FY join is tested below


def test_t14_penalty_measure_view_joins_the_same_program_fy_only(db):
    if not db.exists("mart.vw_penalty_measure"):
        pytest.skip("Phase 6 views not built yet")
    # a PDC ratio on a row is exactly the fact_hrrp ratio of the same hospital, measure and program FY
    mismatched = db.scalar(
        "SELECT COUNT(*) FROM mart.vw_penalty_measure v "
        "JOIN dw.dim_hospital h ON h.facility_id = v.hospital_id "
        "JOIN dw.dim_measure  m ON m.measure_id  = v.measure_id "
        "LEFT JOIN dw.fact_hrrp f ON f.hospital_key = h.hospital_key AND f.measure_key = m.measure_key AND f.program_fy = v.program_fy "
        "WHERE v.pdc_excess_readmission_ratio IS NOT NULL "
        "  AND (f.excess_readmission_ratio IS NULL OR f.excess_readmission_ratio <> v.pdc_excess_readmission_ratio)")
    assert mismatched == 0, f"{mismatched} rows carry a PDC ratio that is not the same-FY ratio of that hospital and measure"
    # a program FY with no loaded ratio file carries no PDC value at all
    leaked = db.scalar("SELECT COUNT(*) FROM mart.vw_penalty_measure WHERE pdc_ratio_file_loaded = 0 "
                       "AND (pdc_excess_readmission_ratio IS NOT NULL OR pdc_ratio_matches IS NOT NULL)")
    assert leaked == 0, f"{leaked} rows of a program FY without a ratio file carry a PDC value"
    # the flag is the truth of the fact table
    bad_flag = db.scalar(
        "SELECT COUNT(*) FROM mart.vw_penalty_measure v WHERE CAST(v.pdc_ratio_file_loaded AS INT) <> "
        "CASE WHEN EXISTS (SELECT 1 FROM dw.fact_hrrp f WHERE f.program_fy = v.program_fy) THEN 1 ELSE 0 END")
    assert bad_flag == 0
    # and the two program years really are both there to be told apart
    fys = [r[0] for r in db.rows("SELECT DISTINCT program_fy FROM mart.vw_penalty_measure ORDER BY 1")]
    assert len(fys) >= 2, f"the penalty view holds {fys}; two program years are expected (D55)"


def test_t14_penalty_view_labels_the_ratio_file_year(db):
    if not db.exists("mart.vw_penalty"):
        pytest.skip("Phase 6 views not built yet")
    bad = db.scalar(
        "SELECT COUNT(*) FROM mart.vw_penalty v WHERE CAST(v.ratio_file_fy_matches AS INT) <> "
        "CASE WHEN EXISTS (SELECT 1 FROM dw.fact_hrrp f WHERE f.program_fy = v.program_fy) THEN 1 ELSE 0 END")
    assert bad == 0
    # the label says which case the row is, in words a reader can check
    mislabelled = db.scalar(
        "SELECT COUNT(*) FROM mart.vw_penalty WHERE (ratio_file_fy_matches = 1 AND fy_label NOT LIKE '%same program FY%') "
        "OR (ratio_file_fy_matches = 0 AND fy_label NOT LIKE '%no hospital-level ratio file%')")
    assert mislabelled == 0
    cols = {r[0] for r in db.rows("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'mart' AND TABLE_NAME = 'vw_penalty'")}
    assert not any("excess_readmission_ratio" in c for c in cols), "vw_penalty must not carry a ratio column (M7)"


def test_t14_no_mart_view_mixes_factor_and_ratio_without_program_fy(db):
    """Structural guard for future views: any mart view with both a penalty/factor column and an excess readmission
    ratio column must carry program_fy and be one of the views whose FY join is tested here."""
    rows = db.rows("SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'mart' ORDER BY 1, 2")
    by_view: dict[str, set[str]] = {}
    for view, col in rows:
        by_view.setdefault(view, set()).add(col.lower())
    assert by_view, "no mart objects found"
    for view, cols in by_view.items():
        has_penalty = any(c in ("payment_adjustment_factor", "penalty_pct") or c.startswith("penalty_") for c in cols)
        has_ratio = any("excess_readmission_ratio" in c for c in cols)
        if has_penalty and has_ratio:
            assert "program_fy" in cols, f"mart.{view} mixes penalty and ratio columns without program_fy (M7)"
            assert view in VIEWS_ALLOWED_TO_JOIN, f"mart.{view} joins penalty and ratio columns but its FY join is not covered by T14"


def test_t14_penalty_label_marks_the_method_break_from_settings(db, settings):
    """vw_penalty.fy_label carries the M5 note on every program FY after settings.method_break_after_fy and on no
    earlier one (D59); the setting reaches the view through mart.scope_settings, which holds exactly one row."""
    brk = settings["method_break_after_fy"]
    assert db.scalar("SELECT COUNT(*) FROM mart.scope_settings") == 1
    assert db.scalar("SELECT method_break_after_fy FROM mart.scope_settings") == brk
    rows = db.rows("SELECT DISTINCT program_fy, CASE WHEN fy_label LIKE '%differ from earlier years (M5)%' THEN 1 ELSE 0 END FROM mart.vw_penalty")
    assert rows, "vw_penalty holds no rows"
    assert all(flag == (1 if fy > brk else 0) for fy, flag in rows), rows
