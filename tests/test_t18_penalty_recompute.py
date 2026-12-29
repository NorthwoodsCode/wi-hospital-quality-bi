"""T18 (fail in scope; fail nationally, with a warn-level list of the withheld-input class, D69): the M12
recomputation of the payment reduction (BUILD_SPEC_ADDENDUM A5, Phase 10).

The published factor is the reported fact (M6); mart.penalty_contribution and mart.penalty_recompute recompute the
reduction from the payment file's per-condition inputs as a check beside it. These tests assert that the check
holds on the loaded data, that the exported views agree with the helpers and with each other, that the cap is
one constant written in two files, and, on labelled synthetic rows inside a rolled-back transaction, that a
median tie, a binding cap, a hospital with no Y indicator, a withheld input and an out-of-tolerance residual each
come out the way M12 says."""

from __future__ import annotations

import re
import warnings
from decimal import Decimal

import pytest

from hqbi import db as hqbi_db
from hqbi.config import SQL_DIR
from hqbi.run_sql import split_batches

SYNTHETIC_PREFIX = "5299"   # test-only CCNs; the test skips if the warehouse ever holds a real one


def _skip_unless_built(db):
    if not db.exists("mart.penalty_recompute") or not db.exists("mart.vw_penalty"):
        pytest.skip("Phase 10 views not built yet")


# ---------------------------------------------------------------- the cap constant, written once per layer

def test_t18_cap_constant_agrees_between_dw_and_mart():
    dw_sql = (SQL_DIR / "30_dw" / "80_fact_hrrp_penalty.sql").read_text(encoding="utf-8")
    mart_sql = (SQL_DIR / "40_mart" / "70_vw_penalty.sql").read_text(encoding="utf-8")
    m_dw = re.search(r"payment_adjustment_factor <= (0\.\d+) THEN 1 ELSE 0 END AS BIT\)\s+AS at_cap_flag", dw_sql)
    m_mart = re.findall(r"CAST\((\d+(?:\.\d+)?) AS DECIMAL\(5,3\)\) AS cap_pct", mart_sql)
    assert m_dw, "80_fact_hrrp_penalty.sql no longer writes at_cap_flag from a factor literal"
    assert len(m_mart) == 1, "the mart cap must be written exactly once (M12 rule 8)"
    assert (1 - Decimal(m_dw.group(1))) * 100 == Decimal(m_mart[0]), (m_dw.group(1), m_mart[0])
    assert "M6" in mart_sql.split("AS cap_pct")[0].rsplit("WITH cap AS", 1)[1], "the cap literal's comment must name M6"


def test_t18_cap_flags_agree_on_the_data(db):
    _skip_unless_built(db)
    # dw: at_cap_flag is the factor at the cap, so penalty_pct is at the cap too
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty WHERE CASE WHEN at_cap_flag = 1 THEN 1 ELSE 0 END <> CASE WHEN penalty_pct >= 3.000 THEN 1 ELSE 0 END") == 0
    # mart: a binding cap (uncapped sum above the cap) only ever appears on a hospital-year CMS published at the cap
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty WHERE cap_binds_flag = 1 AND at_cap_flag = 0") == 0
    # and a hospital-year at the published cap recomputes to at least the cap, within the tolerance
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty p CROSS JOIN mart.scope_settings s "
                     "WHERE p.at_cap_flag = 1 AND p.recompute_matches IS NOT NULL "
                     "AND p.penalty_uncapped_pct < 3.000 - s.penalty_recompute_tolerance_pct") == 0


# ---------------------------------------------------------------- the recomputation holds

def test_t18_tolerance_comes_from_settings_and_drives_the_flag(db, settings):
    _skip_unless_built(db)
    tol = Decimal(str(settings["penalty_recompute_tolerance_pct"]))
    assert db.scalar("SELECT penalty_recompute_tolerance_pct FROM mart.scope_settings") == tol
    mismatched = db.scalar(
        "SELECT COUNT(*) FROM mart.penalty_recompute WHERE recompute_matches IS NOT NULL "
        "AND CAST(recompute_matches AS INT) <> CASE WHEN ABS(recompute_residual_pct) <= tolerance_pct THEN 1 ELSE 0 END")
    assert mismatched == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.penalty_recompute WHERE tolerance_pct <> :t", t=tol) == 0


def test_t18_in_scope_every_hospital_year_recomputes_within_tolerance(db):
    """Fail level in scope (A9): every in-scope hospital-year matches, and no indicator row has a withheld input."""
    _skip_unless_built(db)
    rows = db.rows("SELECT hospital_id, program_fy, penalty_pct, penalty_recomputed_pct, recompute_residual_pct "
                   "FROM mart.vw_penalty WHERE recompute_matches IS NULL OR recompute_matches = 0 ORDER BY 2, 1")
    assert rows == [], f"{len(rows)} in-scope hospital-years do not recompute within the tolerance: {rows[:10]}"
    withheld = db.scalar("SELECT COUNT(*) FROM mart.vw_penalty_measure WHERE penalty_indicator = 1 AND penalty_contribution_pct IS NULL")
    assert withheld == 0, f"{withheld} in-scope indicator rows have a withheld M12 input"
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty") > 0


def test_t18_national_every_recomputable_hospital_year_matches(db):
    """Fail level nationally (A9): the 10.1 profile found no class outside the tolerance."""
    _skip_unless_built(db)
    outside = db.rows("SELECT h.state, h.facility_id, r.program_fy, r.penalty_pct, CAST(r.penalty_recomputed_pct AS DECIMAL(8,4)) "
                      "FROM mart.penalty_recompute r JOIN dw.dim_hospital h ON h.hospital_key = r.hospital_key "
                      "WHERE r.recompute_matches = 0 ORDER BY 1, 2, 3")
    assert outside == [], f"{len(outside)} hospital-years in the payment file recompute outside the tolerance: {outside[:10]}"
    # every hospital-year of the file is in the helper, and none is recomputed twice
    assert db.scalar("SELECT COUNT(*) FROM mart.penalty_recompute") == db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty")
    assert db.scalar("SELECT COUNT(*) FROM (SELECT hospital_key, program_fy FROM mart.penalty_recompute GROUP BY hospital_key, program_fy HAVING COUNT(*) > 1) d") == 0


@pytest.mark.warn
def test_t18_national_withheld_input_class_is_listed(db):
    """Warn level: indicator rows with a withheld input make their hospital-year not recomputable (D69). They are
    listed, never silently summed; the class is expected to stay small and outside the scope."""
    _skip_unless_built(db)
    rows = db.rows("SELECT r.program_fy, h.state, h.facility_id, r.conditions_with_withheld_input "
                   "FROM mart.penalty_recompute r JOIN dw.dim_hospital h ON h.hospital_key = r.hospital_key "
                   "WHERE r.recompute_matches IS NULL ORDER BY 1, 2, 3")
    if rows:
        warnings.warn(f"T18 (warn): {len(rows)} hospital-years are not recomputable because an indicator row has a withheld "
                      f"input (D69): {rows[:12]}", stacklevel=1)
    # the NULL rule is exact: a hospital-year is not recomputable iff one of its indicator rows lacks an input
    assert db.scalar("SELECT COUNT(*) FROM mart.penalty_recompute WHERE CASE WHEN recompute_matches IS NULL THEN 1 ELSE 0 END <> CASE WHEN conditions_with_withheld_input > 0 THEN 1 ELSE 0 END") == 0


def test_t18_stored_excess_is_err_minus_median(db):
    """M12 reads the stored difference; it must be exactly ERR minus the median wherever both are present."""
    _skip_unless_built(db)
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure WHERE err IS NOT NULL AND peer_group_median_err IS NOT NULL "
                     "AND excess_vs_peer_median <> err - peer_group_median_err") == 0
    assert db.scalar("SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure WHERE (err IS NULL OR peer_group_median_err IS NULL) "
                     "AND excess_vs_peer_median IS NOT NULL") == 0


# ---------------------------------------------------------------- the two exported views agree

def test_t18_measure_view_and_penalty_view_agree(db):
    _skip_unless_built(db)
    bad = db.rows(
        "SELECT p.hospital_id, p.program_fy, x.contribution_sum, p.penalty_uncapped_pct, x.share_sum, x.ranked, p.conditions_contributing, x.top1, p.top_contributing_condition "
        "FROM mart.vw_penalty p JOIN ("
        "  SELECT hospital_id, program_fy, SUM(penalty_contribution_pct) AS contribution_sum, SUM(contribution_share_pct) AS share_sum, "
        "         SUM(CASE WHEN contribution_rank IS NOT NULL THEN 1 ELSE 0 END) AS ranked, "
        "         SUM(CASE WHEN penalty_contribution_pct > 0 THEN 1 ELSE 0 END) AS positive, "
        "         MAX(CASE WHEN contribution_rank = 1 THEN condition_code END) AS top1, COUNT(*) AS n "
        "  FROM mart.vw_penalty_measure GROUP BY hospital_id, program_fy) x "
        "  ON x.hospital_id = p.hospital_id AND x.program_fy = p.program_fy "
        "WHERE x.n <> 6 "
        "   OR (p.penalty_uncapped_pct IS NOT NULL AND ABS(x.contribution_sum - p.penalty_uncapped_pct) > 0.0031) "   # six values rounded to 4 decimals
        "   OR (p.penalty_uncapped_pct > 0 AND ABS(x.share_sum - 100) > 0.31) "                                       # six shares rounded to 1 decimal
        "   OR (p.penalty_uncapped_pct IS NOT NULL AND x.ranked <> x.positive) "
        "   OR x.ranked <> ISNULL(p.conditions_contributing, 0) "
        "   OR ISNULL(x.top1, '') <> ISNULL(p.top_contributing_condition, '') "
        "   OR (p.penalty_uncapped_pct IS NULL AND x.ranked > 0)")
    assert bad == [], bad[:5]
    # ranks are 1..k with no gaps, and the order is contribution descending then condition code
    gaps = db.scalar(
        "SELECT COUNT(*) FROM mart.vw_penalty_measure a JOIN mart.vw_penalty_measure b "
        "ON b.hospital_id = a.hospital_id AND b.program_fy = a.program_fy AND b.contribution_rank = a.contribution_rank + 1 "
        "WHERE b.penalty_contribution_pct > a.penalty_contribution_pct "
        "   OR (b.penalty_contribution_pct = a.penalty_contribution_pct AND b.condition_code < a.condition_code)")
    assert gaps == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty_measure m WHERE contribution_rank > 1 AND NOT EXISTS ("
                     "SELECT 1 FROM mart.vw_penalty_measure o WHERE o.hospital_id = m.hospital_id AND o.program_fy = m.program_fy AND o.contribution_rank = m.contribution_rank - 1)") == 0
    # a share is NULL exactly when the uncapped sum is 0 or unknown; a rank is NULL exactly when the contribution is not above 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty_measure m JOIN mart.vw_penalty p ON p.hospital_id = m.hospital_id AND p.program_fy = m.program_fy "
                     "WHERE CASE WHEN m.contribution_share_pct IS NULL THEN 1 ELSE 0 END <> CASE WHEN p.penalty_uncapped_pct IS NULL OR p.penalty_uncapped_pct = 0 THEN 1 ELSE 0 END") == 0
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty_measure m JOIN mart.vw_penalty p ON p.hospital_id = m.hospital_id AND p.program_fy = m.program_fy "
                     "WHERE p.penalty_uncapped_pct IS NOT NULL AND CASE WHEN m.contribution_rank IS NULL THEN 1 ELSE 0 END <> CASE WHEN ISNULL(m.penalty_contribution_pct, 0) = 0 THEN 1 ELSE 0 END") == 0
    # the exported view carries the helper's values, cast
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty p JOIN dw.dim_hospital h ON h.facility_id = p.hospital_id "
                     "JOIN mart.penalty_recompute r ON r.hospital_key = h.hospital_key AND r.program_fy = p.program_fy "
                     "WHERE ISNULL(CAST(r.recompute_matches AS INT), -1) <> ISNULL(CAST(p.recompute_matches AS INT), -1) "
                     "   OR ABS(ISNULL(r.penalty_recomputed_pct, 0) - ISNULL(p.penalty_recomputed_pct, 0)) > 0.00005") == 0
    # a contribution is 0 wherever the indicator is N or NULL, and never NULL there
    assert db.scalar("SELECT COUNT(*) FROM mart.vw_penalty_measure WHERE ISNULL(CAST(penalty_indicator AS INT), 0) = 0 AND ISNULL(penalty_contribution_pct, -1) <> 0") == 0


def test_t18_q16_attributes_one_hospital_year_and_reconciles(db):
    _skip_unless_built(db)
    text = (SQL_DIR / "queries" / "Q16_penalty_contribution.sql").read_text(encoding="utf-8")
    with hqbi_db.connect() as conn:
        cur = conn.cursor()
        sets = []
        for batch in split_batches(text):
            cur.execute(batch)
            while True:
                if cur.description:
                    sets.append(([d[0] for d in cur.description], cur.fetchall()))
                if not cur.nextset():
                    break
    assert len(sets) == 2, [c for c, _ in sets]
    cols, rows = sets[0]
    assert len(rows) == 6 and len({r[cols.index("condition_code")] for r in rows}) == 6
    hosp = {r[cols.index("hospital_id")] for r in rows}
    assert len(hosp) == 1
    share_a, share_b = cols.index("share_of_uncapped_sum_pct"), cols.index("contribution_share_pct")
    for r in rows:
        if r[share_a] is not None and r[share_b] is not None:
            assert abs(r[share_a] - r[share_b]) <= Decimal("0.1"), r
    cols2, rows2 = sets[1]
    assert rows2 and "hospitals_matching" in cols2 and "tolerance_pct" in cols2


# ---------------------------------------------------------------- labelled synthetic edge rows, rolled back

def _counts() -> dict[str, int]:
    with hqbi_db.connect() as conn:
        cur = conn.cursor()
        out = {}
        for t in ("dw.dim_hospital", "dw.fact_hrrp_penalty", "dw.fact_hrrp_penalty_measure"):
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            out[t] = cur.fetchone()[0]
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


N_ROW = dict(eligible_discharges=30, err="0.9000", median="1.0000", indicator=0, ratio="0.0100")


def _hospital_year(cur, fid: str, state: str, fy: int, modifier: str, factor: str, rows: dict[str, dict]) -> None:
    """Insert one synthetic hospital with one payment row and six condition rows (test-only data, C5)."""
    cur.execute("INSERT INTO dw.dim_hospital (facility_id, facility_name, city, state, hospital_type, is_critical_access, health_system_key, system_mapping_source) "
                "VALUES (%s, %s, %s, %s, %s, 0, (SELECT MIN(health_system_key) FROM dw.dim_health_system), 'none')",
                (fid, f"T18 SYNTHETIC HOSPITAL {fid}", "TEST", state, "Acute Care Hospitals"))
    cur.execute("SELECT hospital_key FROM dw.dim_hospital WHERE facility_id = %s", (fid,))
    key = cur.fetchone()[0]
    penalty_pct = (Decimal(1) - Decimal(factor)) * 100
    cur.execute("INSERT INTO dw.fact_hrrp_penalty (hospital_key, program_fy, payment_adjustment_factor, penalty_pct, penalty_pct_published, at_cap_flag, reduction_flag, "
                "dual_proportion, cms_peer_group, neutrality_modifier, measures_eligible, measures_with_penalty_indicator) VALUES (%s, %s, %s, %s, %s, %s, %s, 0.2, 3, %s, 6, %s)",
                (key, fy, factor, str(penalty_pct), str(penalty_pct.quantize(Decimal("0.01"))), 1 if Decimal(factor) <= Decimal("0.97") else 0,
                 1 if Decimal(factor) < 1 else 0, modifier, sum(1 for r in rows.values() if r["indicator"])))
    cur.execute("SELECT condition_code, measure_key FROM dw.dim_measure WHERE measure_family = 'HRRP'")
    keys = dict(cur.fetchall())
    assert set(keys) == set(rows), (set(keys), set(rows))
    for code, r in rows.items():
        excess = None if r["err"] is None or r["median"] is None else str(Decimal(r["err"]) - Decimal(r["median"]))
        cur.execute("INSERT INTO dw.fact_hrrp_penalty_measure (hospital_key, measure_key, program_fy, eligible_discharges, err, peer_group_median_err, excess_vs_peer_median, "
                    "penalty_indicator, drg_payment_ratio, drg_payment_ratio_reason) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (key, keys[code], fy, r["eligible_discharges"], r["err"], r["median"], excess, r["indicator"], r["ratio"], None if r["ratio"] is not None else "not_available"))


def _rows(cur, sql: str, *params):
    cur.execute(sql, params)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def test_t18_labelled_synthetic_edge_rows(txn):
    cur = txn.cursor()
    cur.execute("SELECT OBJECT_ID('mart.penalty_recompute'), OBJECT_ID('mart.vw_penalty'), OBJECT_ID('mart.vw_penalty_measure')")
    if any(v is None for v in cur.fetchone()):
        pytest.skip("Phase 10 views not built yet")
    cur.execute("SELECT COUNT(*) FROM dw.dim_hospital WHERE facility_id LIKE %s", (SYNTHETIC_PREFIX + "%",))
    if cur.fetchone()[0]:
        pytest.skip("the warehouse holds a real CCN with the test prefix")
    cur.execute("SELECT TOP 1 state FROM mart.scope_states ORDER BY state")
    state = cur.fetchone()[0]
    cur.execute("SELECT MAX(program_fy) FROM dw.fact_hrrp_penalty")
    fy = cur.fetchone()[0]
    six = lambda **over: {c: dict(N_ROW, **over.get(c, {})) for c in ("AMI", "CABG", "COPD", "HF", "HIPKNEE", "PN")}  # noqa: E731
    # (a) a Y indicator on a tie at four decimals (D52) contributes 0 and has no rank, even with its DRG payment ratio
    #     withheld (the ratio cannot change a 0); the other Y row carries it all, and the hospital-year stays recomputable
    _hospital_year(cur, "529901", state, fy, "1.0000", "0.9980", six(
        CABG=dict(err="1.0100", median="1.0000", indicator=1, ratio="0.2000"),     # 1 x 0.2 x 0.01 x 100 = 0.2
        COPD=dict(err="0.9935", median="0.9935", indicator=1, ratio=None)))        # tie: max(0, 0) = 0, ratio withheld
    # (b) a binding cap: 4.8135 + 1.203375 = 6.016875 uncapped, capped to 3, published at the cap
    _hospital_year(cur, "529902", state, fy, "0.9627", "0.9700", six(
        HF=dict(err="1.1000", median="1.0000", indicator=1, ratio="0.5000"),
        PN=dict(err="1.0500", median="1.0000", indicator=1, ratio="0.2500")))
    # (c) no Y indicator at all, no reduction
    _hospital_year(cur, "529903", state, fy, "1.0000", "1.0000", six())
    # (d) a Y row with a withheld DRG payment ratio: nothing is recomputed (D69)
    _hospital_year(cur, "529904", state, fy, "1.0000", "0.9950", six(
        AMI=dict(err="1.0500", median="1.0000", indicator=1, ratio=None),
        HF=dict(err="1.0500", median="1.0000", indicator=1, ratio="0.1000")))
    # (e) a residual outside the tolerance: inputs give 0.5, the published reduction is 1.0
    _hospital_year(cur, "529905", state, fy, "1.0000", "0.9900", six(
        AMI=dict(err="1.0500", median="1.0000", indicator=1, ratio="0.1000")))

    pen = {r["hospital_id"]: r for r in _rows(cur, "SELECT * FROM mart.vw_penalty WHERE hospital_id LIKE %s AND program_fy = %s", SYNTHETIC_PREFIX + "%", fy)}
    assert set(pen) == {"529901", "529902", "529903", "529904", "529905"}
    pm = {}
    for r in _rows(cur, "SELECT * FROM mart.vw_penalty_measure WHERE hospital_id LIKE %s AND program_fy = %s", SYNTHETIC_PREFIX + "%", fy):
        pm.setdefault(r["hospital_id"], {})[r["condition_code"]] = r
    D = Decimal

    a = pen["529901"]
    assert (a["penalty_uncapped_pct"], a["penalty_recomputed_pct"], a["recompute_residual_pct"]) == (D("0.2000"), D("0.2000"), D("0.0000"))
    assert (a["recompute_matches"], a["cap_binds_flag"], a["conditions_contributing"], a["top_contributing_condition"]) == (True, False, 1, "CABG")
    assert (pm["529901"]["CABG"]["penalty_contribution_pct"], pm["529901"]["CABG"]["contribution_share_pct"], pm["529901"]["CABG"]["contribution_rank"]) == (D("0.2000"), D("100.0"), 1)
    assert (pm["529901"]["COPD"]["penalty_contribution_pct"], pm["529901"]["COPD"]["contribution_share_pct"], pm["529901"]["COPD"]["contribution_rank"]) == (D("0.0000"), D("0.0"), None)
    assert pm["529901"]["COPD"]["penalty_indicator"] is True and pm["529901"]["COPD"]["drg_payment_ratio"] is None

    b = pen["529902"]
    assert (b["penalty_uncapped_pct"], b["penalty_recomputed_pct"], b["recompute_residual_pct"]) == (D("6.0169"), D("3.0000"), D("0.0000"))
    assert (b["recompute_matches"], b["cap_binds_flag"], b["at_cap_flag"], b["conditions_contributing"], b["top_contributing_condition"]) == (True, True, True, 2, "HF")
    assert (pm["529902"]["HF"]["penalty_contribution_pct"], pm["529902"]["HF"]["contribution_share_pct"], pm["529902"]["HF"]["contribution_rank"]) == (D("4.8135"), D("80.0"), 1)
    assert (pm["529902"]["PN"]["penalty_contribution_pct"], pm["529902"]["PN"]["contribution_share_pct"], pm["529902"]["PN"]["contribution_rank"]) == (D("1.2034"), D("20.0"), 2)

    c = pen["529903"]
    assert (c["penalty_uncapped_pct"], c["penalty_recomputed_pct"], c["recompute_residual_pct"]) == (D("0.0000"), D("0.0000"), D("0.0000"))
    assert (c["recompute_matches"], c["cap_binds_flag"], c["conditions_contributing"], c["top_contributing_condition"]) == (True, False, 0, None)
    assert all(r["penalty_contribution_pct"] == 0 and r["contribution_share_pct"] is None and r["contribution_rank"] is None for r in pm["529903"].values())

    d = pen["529904"]
    assert all(d[k] is None for k in ("penalty_uncapped_pct", "penalty_recomputed_pct", "recompute_residual_pct", "recompute_matches", "cap_binds_flag", "conditions_contributing", "top_contributing_condition")), d
    assert pm["529904"]["AMI"]["penalty_contribution_pct"] is None and pm["529904"]["AMI"]["drg_payment_ratio"] is None
    assert pm["529904"]["HF"]["penalty_contribution_pct"] == D("0.5000")
    assert all(r["contribution_share_pct"] is None and r["contribution_rank"] is None for r in pm["529904"].values())

    e = pen["529905"]
    assert (e["penalty_uncapped_pct"], e["penalty_recomputed_pct"], e["recompute_residual_pct"]) == (D("0.5000"), D("0.5000"), D("-0.5000"))
    assert (e["recompute_matches"], e["cap_binds_flag"], e["conditions_contributing"], e["top_contributing_condition"]) == (False, False, 1, "AMI")
    # the published value is untouched by the recomputation on every synthetic row (M6)
    for fid, factor in (("529901", "0.9980"), ("529902", "0.9700"), ("529903", "1.0000"), ("529904", "0.9950"), ("529905", "0.9900")):
        assert pen[fid]["payment_adjustment_factor"] == D(factor) and pen[fid]["penalty_pct"] == (1 - D(factor)) * 100
