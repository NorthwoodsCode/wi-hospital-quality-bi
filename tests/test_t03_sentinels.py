"""T3: no sentinel text remains in any typed numeric column; no unmapped non-numeric value in raw.

Three angles: (1) raw numeric columns hold only numbers, blanks or mapped sentinels; (2) every typed
numeric column in stg is a numeric SQL type, so text cannot survive; (3) typed value and reason are
consistent: a reason implies a NULL value, and a raw value that is non-empty but typed NULL has a reason.
"""

from __future__ import annotations

# (stg table, raw column) -> (typed column, reason column); a raw key maps to its stg table through conftest.stg_of,
# so the HRRP entries cover raw.hrrp and raw.hrrp_fy2025 alike (D58)
TYPED = {
    ("hgi", "hospital_overall_rating"): ("overall_rating", "overall_rating_reason"),
    ("hgi", "readm_group_measure_count"): ("readm_group_measure_count", "readm_group_measure_count_reason"),
    ("hgi", "count_of_facility_readm_measures"): ("readm_measures_count", "readm_measures_count_reason"),
    ("hgi", "count_of_readm_measures_better"): ("readm_measures_better", "readm_measures_better_reason"),
    ("hgi", "count_of_readm_measures_no_different"): ("readm_measures_no_different", "readm_measures_no_different_reason"),
    ("hgi", "count_of_readm_measures_worse"): ("readm_measures_worse", "readm_measures_worse_reason"),
    ("hrrp", "number_of_discharges"): ("discharges", "discharges_reason"),
    ("hrrp", "number_of_readmissions"): ("readmissions", "readmissions_reason"),
    ("hrrp", "excess_readmission_ratio"): ("excess_readmission_ratio", "err_reason"),
    ("hrrp", "predicted_readmission_rate"): ("predicted_rate", "predicted_rate_reason"),
    ("hrrp", "expected_readmission_rate"): ("expected_rate", "expected_rate_reason"),
    ("unplanned", "denominator"): ("denominator", "denominator_reason"),
    ("unplanned", "score"): ("score", "score_reason"),
    ("unplanned", "lower_estimate"): ("lower_estimate", "lower_estimate_reason"),
    ("unplanned", "higher_estimate"): ("higher_estimate", "higher_estimate_reason"),
    ("unplanned", "number_of_patients"): ("patients", "patients_reason"),
    ("unplanned", "number_of_patients_returned"): ("patients_returned", "patients_returned_reason"),
    ("hcahps", "patient_survey_star_rating"): ("star_rating", "star_rating_reason"),
    ("hcahps", "hcahps_answer_percent"): ("answer_percent", "answer_percent_reason"),
    ("hcahps", "hcahps_linear_mean_value"): ("linear_mean", "linear_mean_reason"),
    ("hcahps", "number_of_completed_surveys"): ("completed_surveys", "completed_surveys_reason"),
    ("hcahps", "survey_response_rate_percent"): ("response_rate_pct", "response_rate_reason"),
    ("mspb", "score"): ("score", "score_reason"),
}
# payment adjustment file (Phase 6): hospital-level columns in stg.penalty, per-condition columns in stg.penalty_measure
PENALTY_TYPED = {
    "payment_adjustment_factor": ("payment_adjustment_factor", "factor_reason"),
    "dual_proportion": ("dual_proportion", "dual_proportion_reason"),
    "peer_group_assignment": ("cms_peer_group", "cms_peer_group_reason"),
    "neutrality_modifier": ("neutrality_modifier", "neutrality_modifier_reason"),
}
PENALTY_CONDITIONS = {"AMI": "ami", "COPD": "copd", "HF": "hf", "PN": "pneumonia", "CABG": "cabg", "HIPKNEE": "tha_tka"}
PENALTY_MEASURE_TYPED = {   # raw column stem -> (stg.penalty_measure typed column, reason column)
    "number_of_eligible_discharges_for_": ("eligible_discharges", "eligible_discharges_reason"),
    "err_for_": ("err", "err_reason"),
    "peer_group_median_err_for_": ("peer_group_median_err", "peer_group_median_err_reason"),
    "drg_payment_ratio_for_": ("drg_payment_ratio", "drg_payment_ratio_reason"),
}
NUMERIC_TYPES = {"int", "tinyint", "smallint", "bigint", "decimal", "numeric"}


def test_t03_no_unmapped_non_numeric_in_raw(db, datasets, staged_keys, stg_of):
    assert staged_keys
    problems = []
    for key in staged_keys:
        cols = datasets["datasets"][key].get("numeric_columns", [])
        if key == "footnotes":
            continue   # a lookup file with no numeric column
        assert cols, f"{key}: numeric_columns not configured"
        # only the payment adjustment files write counts with thousands separators ('1,110', D49) and use the
        # '.'/blank sentinels; a PDC file is held to plain numbers and the sentinels scoped 'all'
        penalty = stg_of(key)[0] == "penalty"
        scopes = "('all', 'penalty')" if penalty else "('all')"
        for col in cols:
            value = f"REPLACE(LTRIM(RTRIM([{col}])), ',', '')" if penalty else f"LTRIM(RTRIM([{col}]))"
            rows = db.rows(
                f"SELECT TOP 5 LTRIM(RTRIM([{col}])), COUNT(*) FROM raw.[{key}] "
                f"WHERE NULLIF(LTRIM(RTRIM([{col}])), '') IS NOT NULL "
                f"  AND TRY_CONVERT(DECIMAL(18,6), {value}) IS NULL "
                f"  AND LTRIM(RTRIM([{col}])) NOT IN (SELECT sentinel FROM stg.sentinel_map WHERE applies_to IN {scopes}) "
                f"GROUP BY LTRIM(RTRIM([{col}]))")
            problems += [f"raw.{key}.{col} = {v!r} ({n} rows)" for v, n in rows]
    assert not problems, "unmapped non-numeric values: " + "; ".join(problems)


def test_t03_typed_columns_are_numeric_types(db, staged_keys, stg_of):
    tables = {stg_of(k)[0] for k in staged_keys}
    expected = {(t, typed) for (t, _), (typed, _) in TYPED.items() if t in tables}
    if "penalty" in tables:
        expected |= {("penalty", typed) for typed, _ in PENALTY_TYPED.values()}
        expected |= {("penalty_measure", typed) for typed, _ in PENALTY_MEASURE_TYPED.values()}
    if "hcahps" in tables:
        expected.add(("hcahps", "value"))
    found = {(t, c): dt for t, c, dt in db.rows(
        "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'stg' "
        "AND TABLE_NAME IN ('hgi', 'hrrp', 'unplanned', 'penalty', 'penalty_measure', 'hcahps', 'mspb')")}
    missing = [c for c in expected if c not in found]
    assert not missing, f"typed columns missing from stg: {missing}"
    not_numeric = [(c, found[c]) for c in expected if found[c] not in NUMERIC_TYPES]
    assert not not_numeric, f"typed columns that are not numeric SQL types: {not_numeric}"


def test_t03_reason_columns_only_hold_mapped_reasons(db):
    cols = db.rows("SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                   "WHERE TABLE_SCHEMA = 'stg' AND COLUMN_NAME LIKE '%[_]reason' AND TABLE_NAME NOT LIKE 'reject%' ORDER BY 1, 2")
    assert cols, "no *_reason columns found in stg"
    for table, col in cols:
        bad = db.scalar(f"SELECT COUNT(*) FROM stg.[{table}] WHERE [{col}] IS NOT NULL AND [{col}] NOT IN (SELECT reason FROM stg.sentinel_map)")
        assert bad == 0, f"stg.{table}.{col} holds {bad} values that are not sentinel_map reasons"


def test_t03_value_and_reason_are_consistent(db, staged_keys, stg_of):
    """reason set => value NULL; raw non-empty and value NULL => reason set (for staged rows). A shared stg table
    (hrrp: one raw table per program FY) is matched to each raw table by _row_num within that table's FY."""
    for key in staged_keys:
        table, pred, _ = stg_of(key)
        _, s_pred, _ = stg_of(key, "s.")
        for (t, raw_col), (typed, reason) in TYPED.items():
            if t != table:
                continue
            both = db.scalar(f"SELECT COUNT(*) FROM stg.[{table}] WHERE {pred} AND [{reason}] IS NOT NULL AND [{typed}] IS NOT NULL")
            assert both == 0, f"stg.{table} ({key}): {both} rows have both {typed} and {reason}"
            silent = db.scalar(
                f"SELECT COUNT(*) FROM stg.[{table}] s JOIN raw.[{key}] r ON r._row_num = s._row_num WHERE {s_pred} "
                f"AND NULLIF(LTRIM(RTRIM(r.[{raw_col}])), '') IS NOT NULL AND s.[{typed}] IS NULL AND s.[{reason}] IS NULL")
            assert silent == 0, f"stg.{table}.{typed} ({key}): {silent} rows became NULL without a reason (silent NULL, R5)"


def test_t03_penalty_value_and_reason_are_consistent(db, staged_keys, stg_of):
    """The same two checks for the payment adjustment files, which share stg.penalty / stg.penalty_measure across
    program FYs: rows are matched to their raw table by _row_num within the FY the table carries."""
    keys = [k for k in staged_keys if stg_of(k)[0] == "penalty"]
    if not keys:
        pytest.skip("no payment adjustment file staged")
    for key in keys:
        _, fy_pred, _ = stg_of(key)
        _, s_pred, _ = stg_of(key, "s.")
        for raw_col, (typed, reason) in PENALTY_TYPED.items():
            both = db.scalar(f"SELECT COUNT(*) FROM stg.penalty WHERE {fy_pred} AND [{reason}] IS NOT NULL AND [{typed}] IS NOT NULL")
            assert both == 0, f"stg.penalty ({key}): {both} rows have both {typed} and {reason}"
            silent = db.scalar(
                f"SELECT COUNT(*) FROM stg.penalty s JOIN raw.[{key}] r ON r._row_num = s._row_num WHERE {s_pred} "
                f"AND NULLIF(LTRIM(RTRIM(r.[{raw_col}])), '') IS NOT NULL AND s.[{typed}] IS NULL AND s.[{reason}] IS NULL")
            assert silent == 0, f"stg.penalty.{typed} ({key}): {silent} silent NULLs (R5)"
        for code, suffix in PENALTY_CONDITIONS.items():
            for stem, (typed, reason) in PENALTY_MEASURE_TYPED.items():
                raw_col = stem + suffix
                both = db.scalar(f"SELECT COUNT(*) FROM stg.penalty_measure WHERE {fy_pred} AND condition_code = '{code}' "
                                 f"AND [{reason}] IS NOT NULL AND [{typed}] IS NOT NULL")
                assert both == 0, f"stg.penalty_measure.{typed} ({key}, {code}): {both} rows have both value and reason"
                silent = db.scalar(
                    f"SELECT COUNT(*) FROM stg.penalty_measure s JOIN raw.[{key}] r ON r._row_num = s._row_num "
                    f"WHERE {s_pred} AND s.condition_code = '{code}' "
                    f"AND NULLIF(LTRIM(RTRIM(r.[{raw_col}])), '') IS NOT NULL AND s.[{typed}] IS NULL AND s.[{reason}] IS NULL")
                assert silent == 0, f"stg.penalty_measure.{typed} ({key}, {code}): {silent} silent NULLs (R5)"
