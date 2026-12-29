"""T20: mart.vw_hospital_summary (BUILD_SPEC_ADDENDUM Phase 12) has one row per hospital in vw_hospital for the
current program FY; its counts equal the aggregates of vw_hrrp_scorecard for that year; lowest <= highest and
both are the scorecard's own extremes with condition_code as the tie-break; hrrp_status is the coverage reason;
the view has no penalty column (M7, T14); the top condition's share on vw_penalty equals the rank-1 share in
vw_penalty_measure (D71). The summary templates, in the build sheet, the DAX measure `Hospital Summary` and the
preview template, contain none of the judgement words as whole words (C3) and agree on their fixed phrases.
"""

from __future__ import annotations

import re

import pytest

from hqbi.config import REPO_ROOT

BANNED = ("worst", "bad", "failing", "best", "strong", "weak", "poor", "good")
SHARED_PHRASES = (
    "HRRP measures reported;", "above 1.0,", "at or below. Lowest ratio:", ". Highest:", "rest on fewer than",
    "discharges (M2).", "No HRRP measure is reported for this hospital for program FY",
    "critical access hospitals are outside HRRP (M8)", "it is not in the HRRP file", "every result is withheld",
    "payment reduction", "% of base operating DRG payments", "largest contribution:", "no payment reduction.",
    "at the 3% maximum", "(D69)",
)


def _built(db) -> None:
    if not db.exists("mart.vw_hospital_summary"):
        pytest.skip("Phase 12 view not built yet")


def test_t20_one_row_per_hospital_in_vw_hospital_for_the_current_fy(db):
    _built(db)
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary") == db.scalar("SELECT COUNT(*) FROM mart.vw_hospital")
    assert db.scalar("SELECT COUNT(*) FROM (SELECT hospital_id FROM mart.vw_hospital EXCEPT SELECT hospital_id FROM mart.vw_hospital_summary) x") == 0
    assert db.scalar("SELECT COUNT(*) FROM (SELECT hospital_id FROM mart.vw_hospital_summary EXCEPT SELECT hospital_id FROM mart.vw_hospital) x") == 0
    assert db.scalar("SELECT COUNT(*) - COUNT(DISTINCT hospital_id) FROM mart.vw_hospital_summary") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary v CROSS JOIN mart.scope_settings c WHERE v.program_fy <> c.current_hrrp_fy") == 0
    # one period label per program FY (D58), carried on every row so the sentence can name it
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary v WHERE v.period_label IS NULL OR v.period_label <> "
                     "(SELECT MAX(s.period_label) FROM mart.vw_hrrp_scorecard s WHERE s.program_fy = v.program_fy)") == 0


def test_t20_counts_equal_the_scorecard_aggregates_for_the_current_fy(db):
    _built(db)
    off = db.scalar("""
        WITH agg AS (
            SELECT s.hospital_id, COUNT(*) AS with_rows,
                   SUM(CASE WHEN s.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END) AS reported,
                   SUM(CASE WHEN s.excess_readmission_ratio > 1 THEN 1 ELSE 0 END) AS above_one,
                   SUM(CASE WHEN s.excess_readmission_ratio <= 1 THEN 1 ELSE 0 END) AS at_or_below_one,
                   SUM(CASE WHEN s.low_volume_flag = 1 THEN 1 ELSE 0 END) AS low_volume,
                   SUM(CASE WHEN s.excess_readmission_ratio IS NOT NULL AND s.discharges IS NULL THEN 1 ELSE 0 END) AS unknown_volume,
                   SUM(CASE WHEN s.state_tukey_outlier = 1 THEN 1 ELSE 0 END) AS tukey
            FROM mart.vw_hrrp_scorecard s CROSS JOIN mart.scope_settings c
            WHERE s.program_fy = c.current_hrrp_fy
            GROUP BY s.hospital_id)
        SELECT COUNT(*) FROM mart.vw_hospital_summary v LEFT JOIN agg a ON a.hospital_id = v.hospital_id
        WHERE v.measures_with_rows <> ISNULL(a.with_rows, 0) OR v.measures_reported <> ISNULL(a.reported, 0)
           OR v.measures_above_one <> ISNULL(a.above_one, 0) OR v.measures_at_or_below_one <> ISNULL(a.at_or_below_one, 0)
           OR v.measures_low_volume <> ISNULL(a.low_volume, 0) OR v.measures_unknown_volume <> ISNULL(a.unknown_volume, 0)
           OR v.measures_state_tukey_outlier <> ISNULL(a.tukey, 0)""")
    assert off == 0, f"{off} summary rows disagree with the scorecard aggregates"
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE measures_above_one + measures_at_or_below_one <> measures_reported "
                     "OR measures_reported > measures_with_rows OR measures_low_volume > measures_with_rows") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE measures_reported > 0") > 0, "some hospital reports"
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary v CROSS JOIN mart.scope_settings c WHERE v.low_volume_threshold <> c.low_volume_threshold") == 0


def test_t20_lowest_and_highest_are_the_scorecard_extremes_with_condition_tie_break(db):
    _built(db)
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE lowest_ratio > highest_ratio") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE "
                     "CASE WHEN measures_reported > 0 THEN 1 ELSE 0 END <> CASE WHEN lowest_ratio IS NOT NULL THEN 1 ELSE 0 END "
                     "OR CASE WHEN lowest_ratio IS NULL THEN 1 ELSE 0 END <> CASE WHEN lowest_ratio_condition IS NULL THEN 1 ELSE 0 END "
                     "OR CASE WHEN highest_ratio IS NULL THEN 1 ELSE 0 END <> CASE WHEN highest_ratio_condition IS NULL THEN 1 ELSE 0 END") == 0
    off = db.scalar("""
        WITH r AS (
            SELECT s.hospital_id, s.condition_code, s.excess_readmission_ratio AS ratio,
                   ROW_NUMBER() OVER (PARTITION BY s.hospital_id ORDER BY s.excess_readmission_ratio ASC,  s.condition_code) AS lo,
                   ROW_NUMBER() OVER (PARTITION BY s.hospital_id ORDER BY s.excess_readmission_ratio DESC, s.condition_code) AS hi
            FROM mart.vw_hrrp_scorecard s CROSS JOIN mart.scope_settings c
            WHERE s.program_fy = c.current_hrrp_fy AND s.excess_readmission_ratio IS NOT NULL)
        SELECT COUNT(*) FROM mart.vw_hospital_summary v
        JOIN r lo ON lo.hospital_id = v.hospital_id AND lo.lo = 1
        JOIN r hi ON hi.hospital_id = v.hospital_id AND hi.hi = 1
        WHERE v.lowest_ratio <> lo.ratio OR v.lowest_ratio_condition <> lo.condition_code
           OR v.highest_ratio <> hi.ratio OR v.highest_ratio_condition <> hi.condition_code""")
    assert off == 0, f"{off} summary rows name an extreme that is not the scorecard's (or break a tie differently)"


def test_t20_hrrp_status_is_the_coverage_reason(db):
    _built(db)
    off = db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary v JOIN mart.vw_coverage c ON c.hospital_id = v.hospital_id AND c.dataset = 'hrrp' "
                    "AND c.reason <> 'not_in_hospital_file' WHERE c.reason <> v.hrrp_status")
    assert off == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE hrrp_status NOT IN "
                     "('reported', 'present_all_suppressed', 'critical_access_exempt', 'not_in_file')") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE (hrrp_status = 'reported') <> (measures_reported > 0)".replace(
        "(hrrp_status = 'reported') <> (measures_reported > 0)",
        "CASE WHEN hrrp_status = 'reported' THEN 1 ELSE 0 END <> CASE WHEN measures_reported > 0 THEN 1 ELSE 0 END")) == 0


def test_t20_view_has_no_penalty_column_and_the_top_share_agrees(db):
    _built(db)
    cols = [r[0].lower() for r in db.rows("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'mart' AND TABLE_NAME = 'vw_hospital_summary'")]
    assert cols, "view has columns"
    leaked = [c for c in cols if "penalty" in c or "factor" in c or "reduction" in c or "excess_readmission_ratio" in c]
    assert not leaked, f"vw_hospital_summary must carry no penalty column (M7, T14): {leaked}"
    for c in ("hospital_id", "hospital_name", "program_fy", "period_label", "hrrp_status", "measures_with_rows", "measures_reported",
              "measures_above_one", "measures_at_or_below_one", "measures_low_volume", "measures_unknown_volume",
              "measures_state_tukey_outlier", "lowest_ratio_condition", "lowest_ratio", "highest_ratio_condition", "highest_ratio"):
        assert c in cols, c
    # D71: the summary's payment line is formatted from the vw_penalty row alone; its share is the rank-1 share
    off = db.scalar("SELECT COUNT(*) FROM mart.vw_penalty p LEFT JOIN mart.vw_penalty_measure m ON m.hospital_id = p.hospital_id "
                    "AND m.program_fy = p.program_fy AND m.contribution_rank = 1 "
                    "WHERE ISNULL(p.top_contribution_share_pct, -1) <> ISNULL(m.contribution_share_pct, -1)")
    assert off == 0, f"{off} vw_penalty rows carry a top share that is not the rank-1 share of vw_penalty_measure"
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty WHERE CASE WHEN top_contributing_condition IS NULL THEN 1 ELSE 0 END "
                     "<> CASE WHEN top_contribution_share_pct IS NULL THEN 1 ELSE 0 END") == 0


def _template_sources() -> dict[str, str]:
    dax = (REPO_ROOT / "bi" / "measures.dax").read_text(encoding="utf-8")
    m = re.search(r"^Hospital Summary =\n(.*?)(?=\n\n\S|\Z)", dax, flags=re.M | re.S)   # the measure runs to the next blank line
    assert m, "bi/measures.dax defines Hospital Summary"
    html = (REPO_ROOT / "src" / "hqbi" / "preview_template.html").read_text(encoding="utf-8")
    h = re.search(r"/\* visual 18 templates \*/(.*?)/\* end visual 18 \*/", html, flags=re.S)
    assert h, "the preview template marks its visual 18 templates"
    sheet = (REPO_ROOT / "bi" / "DASHBOARD_BUILD_SHEET.md").read_text(encoding="utf-8")
    s = re.search(r"^\| 18 \| .*$", sheet, flags=re.M)
    assert s, "the build sheet has a page 2 visual 18 row"
    return {"measures.dax": m.group(0), "preview_template.html": h.group(1), "DASHBOARD_BUILD_SHEET.md": s.group(0)}


def test_t20_summary_templates_carry_no_judgement_word_and_agree_on_their_phrases():
    sources = _template_sources()
    for name, text in sources.items():
        hits = [w for w in BANNED if re.search(rf"\b{w}\b", text, flags=re.I)]
        assert not hits, f"{name} summary template uses {hits} (C3: counts and values only)"
        for phrase in SHARED_PHRASES:
            assert phrase in text, f"{name}: the fixed phrase {phrase!r} is missing, so the three templates have drifted apart"
    assert "measures_low_volume" in sources["DASHBOARD_BUILD_SHEET.md"] and "top_contributing_condition" in sources["DASHBOARD_BUILD_SHEET.md"]
