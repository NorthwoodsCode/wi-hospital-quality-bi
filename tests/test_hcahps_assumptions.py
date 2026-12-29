"""Data facts the Phase 7 documentation states about the HCAHPS survey file (DEVIATIONS D60, METHODOLOGY); each
fails if a later release breaks the statement, so the prose cannot silently go stale (same idea as
test_doc_assumptions.py). Each test names the sentence it protects."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module", autouse=True)
def _needs_phase7(db):
    if not db.exists("dw.fact_hcahps"):
        pytest.skip("Phase 7 facts not built yet")


def test_three_measure_types_by_suffix(db):
    """D60: 'the 107 measure ids are of three types by suffix: 12 star ratings, 11 linear mean scores and 84 answer
    percentages'; the type and the direction are derived from the suffix, never from a list of ids."""
    counts = dict(db.rows("SELECT measure_type, COUNT(DISTINCT measure_id) FROM stg.hcahps GROUP BY measure_type"))
    assert counts == {"star": 12, "linear": 11, "percent": 84}, counts
    assert db.scalar("SELECT COUNT(*) FROM stg.reject_hcahps WHERE reject_reason LIKE '%measure_type_unrecognised%'") == 0
    directions = {r[0]: r[1] for r in db.rows("SELECT better_direction, COUNT(DISTINCT measure_id) FROM stg.hcahps GROUP BY better_direction")}
    assert set(directions) == {"higher", "lower", "none"} and directions["none"] > 0, directions
    assert db.scalar("SELECT COUNT(DISTINCT measure_id) FROM stg.hcahps WHERE measure_type IN ('star', 'linear') AND better_direction <> 'higher'") == 0


def test_value_sits_in_exactly_the_column_its_type_names(db):
    """D60: 'each row carries its value in one of three columns and Not Applicable in the other two'."""
    assert db.scalar("SELECT COUNT(*) FROM stg.reject_hcahps WHERE reject_reason LIKE '%value_in_unexpected_column%'") == 0
    # the other two columns of a row are always 'Not Applicable', so no typed value of a foreign type survives
    assert db.scalar("SELECT COUNT(*) FROM stg.hcahps WHERE (measure_type <> 'star' AND star_rating IS NOT NULL) "
                     "OR (measure_type <> 'percent' AND answer_percent IS NOT NULL) OR (measure_type <> 'linear' AND linear_mean IS NOT NULL)") == 0
    assert db.scalar("SELECT COUNT(*) FROM stg.hcahps WHERE value_reason = 'not_applicable'") == 0, "a row's own value column is never 'Not Applicable'"
    # a withheld value is 'Not Available'; a star or percentage row then carries a footnote saying why, while the file
    # has no footnote column for a linear score, so a withheld linear score carries none (D60)
    assert db.scalar("SELECT COUNT(*) FROM stg.hcahps WHERE value IS NULL AND value_reason <> 'not_available'") == 0
    assert db.scalar("SELECT COUNT(*) FROM stg.hcahps WHERE value IS NULL AND footnote_codes IS NULL AND measure_type <> 'linear'") == 0
    assert db.scalar("SELECT COUNT(*) FROM stg.hcahps WHERE measure_type = 'linear' AND footnote_codes IS NOT NULL") == 0


def test_every_hospital_carries_the_full_set_of_measures(db):
    """D60: 'the survey file carries 107 measure ids for every hospital', so a hospital is in the file with every
    measure or not in it at all, and coverage has no exemption rule for this file: a hospital in the file with
    every value withheld is present_all_suppressed, one outside it not_in_file, never critical_access_exempt."""
    per_hospital = db.rows("SELECT facility_id, COUNT(*) FROM stg.hcahps GROUP BY facility_id HAVING COUNT(*) <> 107")
    assert not per_hospital, f"{len(per_hospital)} hospitals have other than 107 HCAHPS rows"
    reasons = dict(db.rows("SELECT reason, COUNT(*) FROM mart.vw_coverage WHERE dataset = 'hcahps' GROUP BY reason"))
    assert set(reasons) <= {"reported", "present_all_suppressed", "not_in_file", "not_in_hospital_file"}, reasons
    # the reason follows the hospital's own staged rows: in the file with a value, in the file with none, or absent
    staged = dict(db.rows("SELECT s.facility_id, CASE WHEN COUNT(s.value) > 0 THEN 'reported' ELSE 'present_all_suppressed' END "
                          "FROM stg.hcahps s JOIN dw.dim_hospital h ON h.facility_id = s.facility_id "
                          "JOIN mart.scope_states sc ON sc.state = h.state GROUP BY s.facility_id"))
    coverage = dict(db.rows("SELECT hospital_id, reason FROM mart.vw_coverage WHERE dataset = 'hcahps' AND reason <> 'not_in_hospital_file'"))
    assert {k: v for k, v in coverage.items() if v != "not_in_file"} == staged
    assert all(k not in staged for k, v in coverage.items() if v == "not_in_file")
    assert len(coverage) == db.scalar("SELECT COUNT(*) FROM dw.dim_hospital h JOIN mart.scope_states sc ON sc.state = h.state")


def test_answer_percentages_of_a_question_sum_to_one_hundred(db):
    """D60: 'the answer percentages of a question sum to 100 wherever all its answers are published' (integers, so exactly)."""
    groups = db.rows("SELECT facility_id, question_group, SUM(value), COUNT(*), COUNT(value) FROM stg.hcahps WHERE measure_type = 'percent' "
                     "GROUP BY facility_id, question_group HAVING COUNT(*) = COUNT(value) AND SUM(value) <> 100")
    assert not groups, f"{len(groups)} complete answer groups do not sum to 100: {groups[:5]}"
    sizes = {r[0] for r in db.rows("SELECT COUNT(*) FROM (SELECT DISTINCT question_group, measure_id FROM stg.hcahps WHERE measure_type = 'percent') g GROUP BY question_group")}
    assert sizes <= {2, 3}, f"answer groups of unexpected size: {sizes}"


def test_survey_counts_are_hospital_level(db):
    """D60: 'the completed-survey count and the response rate are hospital-level and repeat on every row'."""
    assert db.scalar("SELECT COUNT(*) FROM (SELECT facility_id FROM stg.hcahps GROUP BY facility_id "
                     "HAVING COUNT(DISTINCT ISNULL(completed_surveys, -1)) > 1 OR COUNT(DISTINCT ISNULL(response_rate_pct, -1)) > 1) x") == 0


def test_single_survey_period_and_scope_present(db, settings):
    """README / build sheet: the survey file is one calendar-year period; the in-scope state has hospitals in it."""
    assert db.scalar("SELECT COUNT(DISTINCT period_key) FROM dw.fact_hcahps") == 1
    states = ", ".join(repr(s) for s in settings["states"])
    assert db.scalar(f"SELECT COUNT(DISTINCT hospital_id) FROM mart.vw_hcahps WHERE state IN ({states})") > 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hcahps WHERE measure_id = 'H_STAR_RATING' AND question_group <> 'H_STAR_RATING'") == 0
