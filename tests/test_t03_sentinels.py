"""T3: no sentinel text remains in any typed numeric column; no unmapped non-numeric value in raw.

Three angles: (1) raw numeric columns hold only numbers, blanks or mapped sentinels; (2) every typed
numeric column in stg is a numeric SQL type, so text cannot survive; (3) typed value and reason are
consistent: a reason implies a NULL value, and a raw value that is non-empty but typed NULL has a reason.
"""

from __future__ import annotations

# raw column -> (stg table, typed column, reason column)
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
}
NUMERIC_TYPES = {"int", "tinyint", "smallint", "bigint", "decimal", "numeric"}


def test_t03_no_unmapped_non_numeric_in_raw(db, datasets, staged_keys):
    assert staged_keys
    problems = []
    for key in staged_keys:
        cols = datasets["datasets"][key].get("numeric_columns", [])
        if key == "footnotes":
            continue   # a lookup file with no numeric column
        assert cols, f"{key}: numeric_columns not configured"
        for col in cols:
            rows = db.rows(
                f"SELECT TOP 5 LTRIM(RTRIM([{col}])), COUNT(*) FROM raw.[{key}] "
                f"WHERE NULLIF(LTRIM(RTRIM([{col}])), '') IS NOT NULL "
                f"  AND TRY_CONVERT(DECIMAL(18,6), LTRIM(RTRIM([{col}]))) IS NULL "
                f"  AND LTRIM(RTRIM([{col}])) NOT IN (SELECT sentinel FROM stg.sentinel_map) "
                f"GROUP BY LTRIM(RTRIM([{col}]))")
            problems += [f"raw.{key}.{col} = {v!r} ({n} rows)" for v, n in rows]
    assert not problems, "unmapped non-numeric values: " + "; ".join(problems)


def test_t03_typed_columns_are_numeric_types(db, staged_keys):
    expected = {(t, typed) for (t, _), (typed, _) in TYPED.items() if t in staged_keys}
    found = {(t, c): dt for t, c, dt in db.rows(
        "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'stg' AND TABLE_NAME IN ('hgi', 'hrrp', 'unplanned')")}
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


def test_t03_value_and_reason_are_consistent(db, staged_keys):
    """reason set => value NULL; raw non-empty and value NULL => reason set (for staged rows)."""
    for (key, raw_col), (typed, reason) in TYPED.items():
        if key not in staged_keys:
            continue
        both = db.scalar(f"SELECT COUNT(*) FROM stg.[{key}] WHERE [{reason}] IS NOT NULL AND [{typed}] IS NOT NULL")
        assert both == 0, f"stg.{key}: {both} rows have both {typed} and {reason}"
        silent = db.scalar(
            f"SELECT COUNT(*) FROM stg.[{key}] s JOIN raw.[{key}] r ON r._row_num = s._row_num "
            f"WHERE NULLIF(LTRIM(RTRIM(r.[{raw_col}])), '') IS NOT NULL AND s.[{typed}] IS NULL AND s.[{reason}] IS NULL")
        assert silent == 0, f"stg.{key}.{typed}: {silent} rows became NULL without a reason (silent NULL, R5)"
