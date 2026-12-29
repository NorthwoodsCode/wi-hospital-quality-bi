"""T3: no sentinel text remains in any typed numeric column; no unmapped non-numeric value in raw."""

from __future__ import annotations

from hqbi.naming import snake


def test_t03_no_unmapped_non_numeric_in_raw(db, datasets, staged_keys):
    problems = []
    for key in staged_keys:
        for col in datasets["datasets"][key].get("numeric_columns", []):
            rows = db.rows(
                f"SELECT TOP 5 LTRIM(RTRIM([{col}])), COUNT(*) FROM raw.[{key}] "
                f"WHERE NULLIF(LTRIM(RTRIM([{col}])), '') IS NOT NULL "
                f"  AND TRY_CONVERT(DECIMAL(18,6), LTRIM(RTRIM([{col}]))) IS NULL "
                f"  AND LTRIM(RTRIM([{col}])) NOT IN (SELECT sentinel FROM stg.sentinel_map) "
                f"GROUP BY LTRIM(RTRIM([{col}]))")
            problems += [f"raw.{key}.{col} = {v!r} ({n} rows)" for v, n in rows]
    assert not problems, "unmapped non-numeric values: " + "; ".join(problems)


def test_t03_reason_columns_only_hold_mapped_reasons(db):
    tables = db.rows("SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                     "WHERE TABLE_SCHEMA = 'stg' AND COLUMN_NAME LIKE '%[_]reason' ORDER BY 1, 2")
    assert tables, "no *_reason columns found in stg"
    for table, col in tables:
        bad = db.scalar(f"SELECT COUNT(*) FROM stg.[{table}] WHERE [{col}] IS NOT NULL "
                        f"AND [{col}] NOT IN (SELECT reason FROM stg.sentinel_map)")
        assert bad == 0, f"stg.{table}.{col} holds {bad} values that are not sentinel_map reasons"


def test_t03_typed_numeric_columns_are_numeric_types(db):
    """Every stg column that mirrors a raw numeric column is a numeric SQL type, so no text can survive."""
    cols = db.rows("SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
                   "WHERE TABLE_SCHEMA = 'stg' AND TABLE_NAME IN ('hgi', 'hrrp') "
                   "AND COLUMN_NAME IN ('overall_rating', 'discharges', 'readmissions', 'excess_readmission_ratio', "
                   "'predicted_rate', 'expected_rate', 'readm_measures_count', 'readm_measures_worse')")
    assert cols
    assert all(dt in ("int", "tinyint", "smallint", "decimal", "numeric") for _, _, dt in cols), cols
