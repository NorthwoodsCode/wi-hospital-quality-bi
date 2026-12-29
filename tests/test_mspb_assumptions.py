"""Data facts the Phase 7 documentation states about the Medicare Spending Per Beneficiary file (DEVIATIONS D61);
each fails if a later release breaks the statement. Each test names the sentence it protects."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module", autouse=True)
def _needs_phase7(db):
    if not db.exists("dw.fact_mspb"):
        pytest.skip("Phase 7 facts not built yet")


def test_one_measure_one_period(db):
    """D61: 'the file carries one measure, MSPB-1, over one calendar-year period'."""
    assert db.rows("SELECT DISTINCT measure_id FROM stg.mspb") == [("MSPB-1",)]
    assert db.scalar("SELECT COUNT(DISTINCT period_key) FROM dw.fact_mspb") == 1
    assert db.scalar("SELECT COUNT(*) FROM dw.dim_measure WHERE measure_family = 'MSPB'") == 1
    assert db.rows("SELECT unit, better_direction, condition_code FROM dw.dim_measure WHERE measure_family = 'MSPB'") == [("index", "lower", "MSPB")]


def test_scores_are_positive_ratios_around_one(db):
    """D61 / vw_mspb: 'the score is spending over the national median, so 1.0 is the median': positive, with
    hospitals on both sides of 1.0 nationally."""
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_mspb WHERE score <= 0") == 0
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_mspb WHERE score < 1.0") > 0 and db.scalar("SELECT COUNT(*) FROM dw.fact_mspb WHERE score > 1.0") > 0
    assert db.scalar("SELECT COUNT(*) FROM stg.mspb WHERE score IS NULL AND score_reason <> 'not_available'") == 0


def test_critical_access_hospitals_are_in_the_file_without_a_score(db):
    """D61 / vw_coverage: 'the file carries critical access hospitals with every score withheld and a footnote', so
    such a hospital is present_all_suppressed, never critical_access_exempt, and no footnote-less withheld score exists."""
    cah = db.rows("SELECT COUNT(*), SUM(CASE WHEN f.score IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN f.footnote_codes IS NULL THEN 1 ELSE 0 END) "
                  "FROM dw.fact_mspb f JOIN dw.dim_hospital h ON h.hospital_key = f.hospital_key WHERE h.is_critical_access = 1")[0]
    assert cah[0] > 0 and cah[1] == 0 and cah[2] == 0, cah
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_coverage WHERE dataset = 'mspb' AND reason = 'critical_access_exempt'") == 0
    assert db.scalar("SELECT COUNT(*) FROM stg.mspb WHERE score IS NULL AND footnote_codes IS NULL") == 0
