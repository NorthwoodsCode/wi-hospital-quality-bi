"""Data facts the Phase 6 documentation states about the payment adjustment files; each fails if a later release
breaks the statement, so the prose cannot silently go stale (same idea as test_doc_assumptions.py)."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module", autouse=True)
def _needs_phase6(db):
    if not db.exists("dw.fact_hrrp_penalty"):
        pytest.skip("Phase 6 facts not built yet")


def test_published_reduction_percentage_equals_one_minus_factor(db):
    """DEVIATIONS D47 / METHODOLOGY M6: CMS's 'Payment reduction percentage' is (1 - factor) x 100 on every row."""
    assert db.scalar("SELECT COUNT(*) FROM stg.reject_penalty WHERE reject_reason LIKE '%reduction_pct_disagrees%'") == 0
    assert db.scalar("SELECT COUNT(*) FROM stg.penalty WHERE penalty_pct_published IS NULL") == 0
    assert db.scalar("SELECT COUNT(*) FROM stg.penalty WHERE ABS((1 - payment_adjustment_factor) * 100 - penalty_pct_published) > 0.005") == 0


def test_payment_file_err_equals_pdc_err_wherever_both_report(db):
    """F16 / D53: for the program FY both files share, every ratio present in both is identical to four decimals."""
    shared = db.scalar("SELECT COUNT(DISTINCT p.program_fy) FROM dw.fact_hrrp_penalty p WHERE EXISTS (SELECT 1 FROM dw.fact_hrrp f WHERE f.program_fy = p.program_fy)")
    if not shared:
        pytest.skip("no program FY shared by the payment file and the ratio file")
    differ = db.scalar(
        "SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure pm JOIN dw.fact_hrrp f "
        "ON f.hospital_key = pm.hospital_key AND f.measure_key = pm.measure_key AND f.program_fy = pm.program_fy "
        "WHERE pm.err IS NOT NULL AND f.excess_readmission_ratio IS NOT NULL AND pm.err <> f.excess_readmission_ratio")
    assert differ == 0, f"{differ} hospital x condition rows have different ERRs in the two files for the same program FY"
    pdc_only = db.scalar(
        "SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure pm JOIN dw.fact_hrrp f "
        "ON f.hospital_key = pm.hospital_key AND f.measure_key = pm.measure_key AND f.program_fy = pm.program_fy "
        "WHERE pm.err IS NULL AND f.excess_readmission_ratio IS NOT NULL")
    assert pdc_only == 0, f"{pdc_only} rows have a PDC ratio but no payment-file ERR (the docs say the payment file reports from the first discharge)"


def test_penalty_indicator_follows_the_published_rule_up_to_ties(db):
    """D52: indicator Y means 25+ eligible discharges and an ERR not below the CMS peer-group median; indicator N
    with 25+ discharges means an ERR not above it. Ties at four decimals go either way, so <= and >= here."""
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure WHERE penalty_indicator = 1 "
                     "AND (eligible_discharges IS NULL OR eligible_discharges < 25 OR err < peer_group_median_err)") == 0
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure WHERE penalty_indicator = 0 "
                     "AND eligible_discharges >= 25 AND err > peer_group_median_err") == 0
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure WHERE penalty_indicator IS NULL") == 0
    # measures_eligible / measures_with_penalty_indicator on the hospital fact are the per-condition counts
    assert db.scalar(
        "SELECT COUNT(*) FROM dw.fact_hrrp_penalty p JOIN ("
        "  SELECT hospital_key, program_fy, SUM(CASE WHEN eligible_discharges >= 25 THEN 1 ELSE 0 END) e, SUM(CASE WHEN penalty_indicator = 1 THEN 1 ELSE 0 END) y "
        "  FROM dw.fact_hrrp_penalty_measure GROUP BY hospital_key, program_fy) x "
        "ON x.hospital_key = p.hospital_key AND x.program_fy = p.program_fy "
        "WHERE x.e <> p.measures_eligible OR x.y <> p.measures_with_penalty_indicator") == 0


def test_no_critical_access_hospital_is_in_the_payment_file(db):
    """METHODOLOGY M8: critical access hospitals are paid outside IPPS and are not in HRRP, so none carries a factor."""
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty p JOIN dw.dim_hospital h ON h.hospital_key = p.hospital_key WHERE h.is_critical_access = 1") == 0


def test_the_two_program_years_are_the_ratio_file_year_and_the_newest(db, settings):
    """BUILD_SPEC §13: penalty years = the FY matching the ratio file plus the newest FY, labelled separately."""
    assert settings.get("penalty_years") == "ratio_fy_plus_newest"
    ratio_fy = db.scalar("SELECT MAX(program_fy) FROM dw.fact_hrrp")
    fys = [r[0] for r in db.rows("SELECT DISTINCT program_fy FROM dw.fact_hrrp_penalty ORDER BY 1")]
    assert ratio_fy in fys, f"the ratio file's FY {ratio_fy} has no payment file loaded ({fys})"
    assert max(fys) >= ratio_fy
    labels = dict(db.rows("SELECT program_fy, MAX(CAST(ratio_file_fy_matches AS INT)) FROM mart.vw_penalty GROUP BY program_fy"))
    assert labels.get(ratio_fy) == 1 and all(v == 0 for fy, v in labels.items() if fy != ratio_fy)


def test_fy2026_blank_pneumonia_cells_coincide_with_no_eligible_discharges(db):
    """D46: in the FY 2026 file the pneumonia block leaves cells blank where the other blocks write '.', and every
    such row has '.' in its DRG payment ratio; 'blank' is kept as its own reason rather than inferred."""
    rows = db.rows("SELECT condition_code, drg_payment_ratio_reason, COUNT(*) FROM stg.penalty_measure "
                   "WHERE eligible_discharges_reason = 'blank' GROUP BY condition_code, drg_payment_ratio_reason")
    for code, drg_reason, n in rows:
        assert drg_reason == "no_eligible_discharges", (code, drg_reason, n)
