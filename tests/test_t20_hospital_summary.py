"""T20: mart.vw_hospital_summary (BUILD_SPEC_ADDENDUM Phase 12) has one row per hospital in vw_hospital for the
current program FY; its counts equal the aggregates of vw_hrrp_scorecard for that year; lowest <= highest and
both are the scorecard's own extremes with condition_code as the tie-break; hrrp_status is the coverage reason;
the view has no penalty column (M7, T14); the top condition's share on vw_penalty equals the rank-1 share in
vw_penalty_measure (D71). Labelled SYNTHETIC rows in a rolled-back transaction pin a tie at the lowest and at the
highest ratio, a low-volume row and an unknown-volume row (C5: test-only, never written). The summary templates,
in the build sheet, the DAX measure `Hospital Summary` and the preview template, contain none of the judgement
words as whole words (C3), carry their fixed clauses in the same order (D72) and the same number formats, and
the preview's JavaScript renders the 12.2 sentences exactly (run under node where it exists).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from hqbi import db as hqbi_db
from hqbi.config import REPO_ROOT

BANNED = ("worst", "bad", "failing", "best", "strong", "weak", "poor", "good", "worse", "better")
# the fixed clauses of each template, in template order; every copy must carry each sequence in this order (D72)
ORDERED_PHRASES = (
    ("HRRP measures reported;", "above 1.0,", "at or below. Lowest ratio:", ". Highest:", "rest on fewer than", "discharges (M2)."),
    ("No HRRP measure is reported for this hospital for program FY", "critical access hospitals are outside HRRP (M8)",
     "it is not in the HRRP file", "every result is withheld"),
    ("payment reduction", "% of base operating DRG payments", "; largest contribution:",
     "not recomputable, a per-condition input is withheld (D69)", "; at the 3% maximum.", "no payment reduction."),
)
FORMATS = {   # the copy -> the text that fixes each number's format (ratios 4 decimals, the reduction 3, the share 1; D72)
    "measures.dax": ('"0.0000"', '"0.000"', '"0.0"'),
    "preview_template.html": ("fmt(s.lowest_ratio, 4)", "fmt(s.highest_ratio, 4)", "fmt(r.penalty_pct, 3)", "fmt(r.top_contribution_share_pct, 1)"),
    "DASHBOARD_BUILD_SHEET.md": ("ratios 4 decimals", "the reduction 3 decimals", "the share 1 decimal"),
}
SYNTHETIC_PREFIX = "5299"   # test-only CCNs, as in T18; the test skips if the warehouse ever holds a real one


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
        LEFT JOIN r lo ON lo.hospital_id = v.hospital_id AND lo.lo = 1
        LEFT JOIN r hi ON hi.hospital_id = v.hospital_id AND hi.hi = 1
        WHERE v.measures_reported > 0
          AND (lo.hospital_id IS NULL OR hi.hospital_id IS NULL
               OR v.lowest_ratio <> lo.ratio OR v.lowest_ratio_condition <> lo.condition_code
               OR v.highest_ratio <> hi.ratio OR v.highest_ratio_condition <> hi.condition_code)""")
    assert off == 0, f"{off} summary rows name an extreme that is not the scorecard's (or break a tie differently, or have none)"


def test_t20_hrrp_status_is_the_coverage_reason(db):
    _built(db)
    off = db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary v JOIN mart.vw_coverage c ON c.hospital_id = v.hospital_id AND c.dataset = 'hrrp' "
                    "AND c.reason <> 'not_in_hospital_file' WHERE c.reason <> v.hrrp_status")
    assert off == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE hrrp_status NOT IN "
                     "('reported', 'present_all_suppressed', 'critical_access_exempt', 'not_in_file')") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_hospital_summary WHERE "
                     "CASE WHEN hrrp_status = 'reported' THEN 1 ELSE 0 END <> CASE WHEN measures_reported > 0 THEN 1 ELSE 0 END") == 0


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


def test_t20_summary_templates_carry_no_judgement_word_and_agree_on_their_clauses_in_order():
    sources = _template_sources()
    for name, text in sources.items():
        hits = [w for w in BANNED if re.search(rf"\b{w}\b", text, flags=re.I)]
        assert not hits, f"{name} summary template uses {hits} (C3: counts and values only)"
        for sequence in ORDERED_PHRASES:
            pos = 0
            for phrase in sequence:
                found = text.find(phrase, pos)
                assert found >= 0, f"{name}: the fixed clause {phrase!r} is missing or out of order after position {pos} (D72)"
                pos = found + len(phrase)
        for marker in FORMATS[name]:
            assert marker in text, f"{name}: number format {marker!r} missing (ratios 4 decimals, the reduction 3, the share 1; D72)"
    assert "measures_low_volume" in sources["DASHBOARD_BUILD_SHEET.md"] and "top_contributing_condition" in sources["DASHBOARD_BUILD_SHEET.md"]


# The 12.2 sentences the preview's JavaScript must produce for given rows. The rows are TEST INPUTS to a text
# template, labelled synthetic (C5): nothing here is data.
RENDER_CASES = [
    {"s": {"program_fy": 2026, "period_label": "2021-07-01 to 2024-06-30", "hrrp_status": "reported", "measures_with_rows": 6, "measures_reported": 5,
           "measures_above_one": 3, "measures_at_or_below_one": 2, "measures_low_volume": 2, "low_volume_threshold": 25,
           "lowest_ratio_condition": "COPD", "lowest_ratio": 0.9516, "highest_ratio_condition": "AMI", "highest_ratio": 1.0889},
     "pen": [{"program_fy": 2027, "penalty_pct": 3, "at_cap_flag": 1, "top_contributing_condition": "HIPKNEE", "top_contribution_share_pct": 100},
             {"program_fy": 2026, "penalty_pct": 0.39, "at_cap_flag": 0, "top_contributing_condition": "AMI", "top_contribution_share_pct": 45.6},
             {"program_fy": 2025, "penalty_pct": 0, "at_cap_flag": 0, "top_contributing_condition": None, "top_contribution_share_pct": None},
             {"program_fy": 2024, "penalty_pct": 0.5, "at_cap_flag": 0, "top_contributing_condition": None, "top_contribution_share_pct": None}],
     "expect": ["Program FY 2026 (2021-07-01 to 2024-06-30): 5 of 6 HRRP measures reported; 3 above 1.0, 2 at or below. Lowest ratio: COPD 0.9516. Highest: AMI 1.0889. 2 rest on fewer than 25 discharges (M2).",
                "Program FY 2027: payment reduction 3.000% of base operating DRG payments; largest contribution: HIPKNEE (100.0%); at the 3% maximum.",
                "Program FY 2026: payment reduction 0.390% of base operating DRG payments; largest contribution: AMI (45.6%).",
                "Program FY 2025: no payment reduction.",
                "Program FY 2024: payment reduction 0.500% of base operating DRG payments; largest contribution: not recomputable, a per-condition input is withheld (D69)."]},
    {"s": {"program_fy": 2026, "period_label": "2021-07-01 to 2024-06-30", "hrrp_status": "reported", "measures_with_rows": 6, "measures_reported": 1,
           "measures_above_one": 0, "measures_at_or_below_one": 1, "measures_low_volume": 0, "low_volume_threshold": 25,
           "lowest_ratio_condition": "PN", "lowest_ratio": 1.0, "highest_ratio_condition": "PN", "highest_ratio": 1.0},
     "pen": [],
     "expect": ["Program FY 2026 (2021-07-01 to 2024-06-30): 1 of 6 HRRP measures reported; 0 above 1.0, 1 at or below. Lowest ratio: PN 1.0000. Highest: PN 1.0000."]},
    {"s": {"program_fy": 2026, "period_label": "2021-07-01 to 2024-06-30", "hrrp_status": "critical_access_exempt", "measures_with_rows": 0, "measures_reported": 0,
           "measures_above_one": 0, "measures_at_or_below_one": 0, "measures_low_volume": 0, "low_volume_threshold": 25},
     "pen": [], "expect": ["No HRRP measure is reported for this hospital for program FY 2026: critical access hospitals are outside HRRP (M8)."]},
    {"s": {"program_fy": 2026, "hrrp_status": "present_all_suppressed", "measures_reported": 0, "measures_low_volume": 0},
     "pen": [{"program_fy": 2026, "penalty_pct": 0, "at_cap_flag": 0, "top_contributing_condition": None, "top_contribution_share_pct": None}],
     "expect": ["No HRRP measure is reported for this hospital for program FY 2026: every result is withheld.", "Program FY 2026: no payment reduction."]},
    {"s": {"program_fy": 2026, "hrrp_status": "not_in_file", "measures_reported": 0, "measures_low_volume": 0}, "pen": [],
     "expect": ["No HRRP measure is reported for this hospital for program FY 2026: it is not in the HRRP file."]},
    {"s": None, "pen": [], "expect": ["No summary row for this hospital in vw_hospital_summary.csv."]},
]


def test_t20_preview_templates_render_the_12_2_sentences(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on the PATH; the rendered-sentence check needs it")
    block = _template_sources()["preview_template.html"]
    script = (
        "const fmt = (v, d) => v == null ? '' : Number(v).toFixed(d);\n"   # the page's formatters, without locale separators
        "const fInt = v => v == null ? '' : String(v);\n"
        + block
        + "\nconst cases = JSON.parse(process.argv[2]);\n"
        "console.log(JSON.stringify(cases.map(c => summaryLines(c.s === null ? undefined : c.s, c.pen))));\n"
    )
    path = tmp_path / "summary_templates.js"
    path.write_text(script, encoding="utf-8")
    out = subprocess.run([node, str(path), json.dumps(RENDER_CASES)], capture_output=True, text=True, timeout=60, check=False)
    assert out.returncode == 0, out.stderr[-800:]
    rendered = json.loads(out.stdout)
    for case, lines in zip(RENDER_CASES, rendered):
        assert lines == case["expect"], f"rendered {lines} != expected {case['expect']}"


def _counts() -> dict[str, int]:
    with hqbi_db.connect() as conn:
        cur = conn.cursor()
        out = {}
        for tbl in ("dw.dim_hospital", "dw.fact_hrrp"):
            cur.execute(f"SELECT COUNT(*) FROM {tbl}")
            out[tbl] = cur.fetchone()[0]
        return out


@pytest.fixture
def txn():
    """One non-autocommit connection; the synthetic rows are rolled back whatever happens."""
    before = _counts()
    conn = hqbi_db.connect(autocommit=False)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()
    assert _counts() == before, "the rollback did not hold"


def test_t20_labelled_synthetic_edge_rows(txn):
    """A tie at the lowest and at the highest ratio (condition_code breaks it), one low-volume row, one unknown-volume
    row and one not-reported row, on a SYNTHETIC hospital that exists only inside this rolled-back transaction."""
    cur = txn.cursor()
    cur.execute("SELECT OBJECT_ID('mart.vw_hospital_summary')")
    if cur.fetchone()[0] is None:
        pytest.skip("Phase 12 view not built yet")
    cur.execute("SELECT COUNT(*) FROM dw.dim_hospital WHERE facility_id LIKE %s", (SYNTHETIC_PREFIX + "%",))
    if cur.fetchone()[0]:
        pytest.skip("the warehouse holds a CCN with the synthetic prefix; the edge rows would be ambiguous")
    cur.execute("SELECT TOP 1 state FROM mart.scope_states ORDER BY state")
    state = cur.fetchone()[0]
    cur.execute("SELECT current_hrrp_fy, low_volume_threshold FROM mart.scope_settings")
    fy, threshold = cur.fetchone()
    cur.execute("SELECT TOP 1 period_key FROM dw.fact_hrrp WHERE program_fy = %s", (fy,))
    period_key = cur.fetchone()[0]
    fid = SYNTHETIC_PREFIX + "01"
    cur.execute("INSERT INTO dw.dim_hospital (facility_id, facility_name, city, state, hospital_type, is_critical_access, health_system_key, system_mapping_source) "
                "VALUES (%s, %s, 'TEST', %s, 'Acute Care Hospitals', 0, (SELECT MIN(health_system_key) FROM dw.dim_health_system), 'none')",
                (fid, f"T20 SYNTHETIC HOSPITAL {fid}", state))
    cur.execute("SELECT hospital_key FROM dw.dim_hospital WHERE facility_id = %s", (fid,))
    key = cur.fetchone()[0]
    cur.execute("SELECT condition_code, measure_key FROM dw.dim_measure WHERE measure_family = 'HRRP'")
    keys = dict(cur.fetchall())
    low = threshold - 1
    rows = {   # condition: (ratio, discharges, not_reported_reason, discharges_reason); PN has no row at all
        "AMI":     ("1.0500", 40, None, None),             # tie for the highest with HIPKNEE: AMI sorts first
        "CABG":    ("0.9000", None, None, "not_available"),  # tie for the lowest with COPD: CABG sorts first; discharges withheld (unknown volume)
        "COPD":    ("0.9000", low, None, None),            # low-volume row
        "HF":      (None, 10, "too_few_to_report", None),  # not reported
        "HIPKNEE": ("1.0500", 50, None, None),
    }
    for code, (ratio, discharges, reason, d_reason) in rows.items():
        cur.execute("INSERT INTO dw.fact_hrrp (hospital_key, measure_key, period_key, program_fy, discharges, excess_readmission_ratio, not_reported_reason, "
                    "discharges_reason, low_volume_flag, excess_flag) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (key, keys[code], period_key, fy, discharges, ratio, reason, d_reason,
                     None if ratio is None else (1 if discharges is not None and discharges < threshold else 0),
                     None if ratio is None else (1 if float(ratio) > 1 else 0)))
    cur.execute("SELECT * FROM mart.vw_hospital_summary WHERE hospital_id = %s", (fid,))
    cols = [d[0] for d in cur.description]
    got = [dict(zip(cols, r)) for r in cur.fetchall()]
    assert len(got) == 1, got
    s = got[0]
    assert (s["program_fy"], s["hrrp_status"], s["measures_with_rows"], s["measures_reported"]) == (fy, "reported", 5, 4)
    assert (s["measures_above_one"], s["measures_at_or_below_one"], s["measures_low_volume"], s["measures_unknown_volume"]) == (2, 2, 1, 1)
    assert (s["lowest_ratio_condition"], str(s["lowest_ratio"])) == ("CABG", "0.9000"), "the lowest tie breaks on condition_code"
    assert (s["highest_ratio_condition"], str(s["highest_ratio"])) == ("AMI", "1.0500"), "the highest tie breaks on condition_code"
    assert s["low_volume_threshold"] == threshold and s["period_label"]
