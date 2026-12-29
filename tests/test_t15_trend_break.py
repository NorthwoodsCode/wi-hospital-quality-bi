"""T15: the year-over-year view compares a hospital's measure with its own prior program year only, computes a
change only when both years report, and flags a pair of years that straddles the M5 method break exactly as
config/settings.yml places it (Phase 7, D58). Single-year findings read one program FY."""

from __future__ import annotations

import pytest

from hqbi.config import SQL_DIR


@pytest.fixture(scope="module", autouse=True)
def _needs_trend(db):
    if not db.exists("mart.vw_hrrp_trend"):
        pytest.skip("Phase 7 views not built yet")


def test_t15_two_program_years_and_the_current_one_is_the_newest(db, source_manifest):
    fys = [r[0] for r in db.rows("SELECT DISTINCT program_fy FROM dw.fact_hrrp ORDER BY 1")]
    assert len(fys) >= 2, f"the ratio fact holds {fys}; the archive year is expected beside the current one (D58)"
    current = db.scalar("SELECT current_hrrp_fy FROM mart.scope_settings")
    assert current == max(fys) == source_manifest["datasets"]["hrrp"]["program_fy"]


def test_t15_prior_year_is_the_same_hospital_and_measure(db):
    bad = db.scalar(
        "SELECT COUNT(*) FROM mart.vw_hrrp_trend t "
        "JOIN dw.dim_hospital h ON h.facility_id = t.hospital_id JOIN dw.dim_measure m ON m.measure_id = t.measure_id "
        "LEFT JOIN dw.fact_hrrp p ON p.hospital_key = h.hospital_key AND p.measure_key = m.measure_key AND p.program_fy = t.prior_fy "
        "WHERE t.prior_fy IS NOT NULL AND (p.program_fy IS NULL OR ISNULL(p.excess_readmission_ratio, -1) <> ISNULL(t.prior_ratio, -1) "
        "   OR ISNULL(p.discharges, -1) <> ISNULL(t.prior_discharges, -1))")
    assert bad == 0, f"{bad} rows carry a prior-year value that is not that hospital and measure's own earlier fact"
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE prior_fy >= program_fy") == 0
    # the earliest year a hospital-measure holds has no prior; every later one has exactly the previous held year
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend t WHERE t.prior_fy IS NULL AND EXISTS ("
                     "SELECT 1 FROM mart.vw_hrrp_trend e WHERE e.hospital_id = t.hospital_id AND e.measure_id = t.measure_id AND e.program_fy < t.program_fy)") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend t WHERE t.prior_fy IS NOT NULL AND t.prior_fy <> ("
                     "SELECT MAX(e.program_fy) FROM mart.vw_hrrp_trend e WHERE e.hospital_id = t.hospital_id AND e.measure_id = t.measure_id "
                     "AND e.program_fy < t.program_fy)") == 0, "a prior year that is not the latest earlier year held"


def test_t15_change_only_when_both_years_report(db):
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE ratio_change IS NOT NULL AND (excess_readmission_ratio IS NULL OR prior_ratio IS NULL)") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE ratio_change IS NULL AND excess_readmission_ratio IS NOT NULL AND prior_ratio IS NOT NULL") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE ratio_change <> CAST(excess_readmission_ratio - prior_ratio AS DECIMAL(7,4))") == 0
    statuses = {r[0] for r in db.rows("SELECT DISTINCT change_status FROM mart.vw_hrrp_trend")}
    assert statuses <= {"first_year_held", "neither_year_reported", "current_year_not_reported", "prior_year_not_reported", "rose", "fell", "unchanged"}
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE (change_status = 'rose' AND ratio_change <= 0) OR (change_status = 'fell' AND ratio_change >= 0) "
                     "OR (change_status = 'unchanged' AND ratio_change <> 0)") == 0


def test_t15_method_break_flag_follows_settings(db, settings):
    brk = settings["method_break_after_fy"]
    assert db.rows("SELECT last_fy_before_break, first_fy_after_break FROM mart.method_breaks") == [(brk, brk + 1)]
    assert db.scalar("SELECT method_break_after_fy FROM mart.scope_settings") == brk
    wrong = db.scalar(
        f"SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE prior_fy IS NOT NULL AND CAST(method_break_flag AS INT) <> "
        f"CASE WHEN prior_fy <= {brk} AND program_fy > {brk} THEN 1 ELSE 0 END")
    assert wrong == 0, f"{wrong} rows flag the method break differently from settings.method_break_after_fy = {brk}"
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE prior_fy IS NULL AND method_break_flag IS NOT NULL") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hrrp_trend WHERE (method_break_flag = 1 AND break_note IS NULL) "
                     "OR (ISNULL(method_break_flag, 0) = 0 AND break_note IS NOT NULL)") == 0


def test_t15_single_year_findings_read_the_current_program_fy_only():
    """Every finding that reads the HRRP scorecard or fact without grouping by program FY restricts itself to the
    current year, so a second loaded year never doubles a count (F02-F09, F14; F10 groups by FY, F13 filters)."""
    for path in sorted((SQL_DIR / "findings").glob("F*.sql")):
        text = path.read_text(encoding="utf-8")
        reads_hrrp = "vw_hrrp_scorecard" in text or "dw.fact_hrrp " in text or "dw.fact_hrrp\n" in text
        if not reads_hrrp or path.name.startswith(("F10_", "F13_", "F15_", "F16_", "F17_", "F21_")):
            continue
        assert "current_hrrp_fy" in text, f"{path.name} reads HRRP ratios without restricting to mart.scope_settings.current_hrrp_fy"


def test_t15_scorecard_peer_statistics_are_per_program_fy(db):
    rows = db.rows("SELECT s.measure_id, s.program_fy, MAX(s.national_peer_n), "
                   "(SELECT COUNT(*) FROM dw.fact_hrrp f JOIN dw.dim_measure m ON m.measure_key = f.measure_key "
                   " WHERE m.measure_id = s.measure_id AND f.program_fy = s.program_fy AND f.excess_readmission_ratio IS NOT NULL AND ISNULL(f.low_volume_flag, 0) = 0) "
                   "FROM mart.vw_hrrp_scorecard s GROUP BY s.measure_id, s.program_fy")
    assert rows and all(n == expected for _, _, n, expected in rows), rows
