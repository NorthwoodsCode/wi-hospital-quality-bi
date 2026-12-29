"""Staging rules exercised on SYNTHETIC rows (BUILD_SPEC §0 rule 5: test-only edge cases, clearly labelled).

The rows below are made up; they are appended to raw.hgi / raw.hrrp inside one transaction on one
connection, the staging SQL is re-run on that connection, the assertions run, and the transaction is
rolled back. SQL Server rolls back DDL too, so the database is byte-for-byte as before afterwards.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from hqbi import db
from hqbi.config import SQL_DIR
from hqbi.naming import snake
from hqbi.run_sql import run_file

STG_FILES = ["00_sentinel_map.sql", "10_stg_hgi.sql", "20_stg_hrrp.sql"]
HRRP_COLS = ["Facility Name", "Facility ID", "State", "Measure Name", "Number of Discharges", "Footnote",
             "Excess Readmission Ratio", "Predicted Readmission Rate", "Expected Readmission Rate",
             "Number of Readmissions", "Start Date", "End Date"]
HGI_COLS = ["Facility ID", "Facility Name", "Address", "City/Town", "State", "ZIP Code", "County/Parish", "Telephone Number",
            "Hospital Type", "Hospital Ownership", "Emergency Services", "Meets criteria for birthing friendly designation",
            "Hospital overall rating", "Hospital overall rating footnote"]
BASE_ROW = 9_000_000   # far above any real _row_num


def _insert(cur, table: str, header: list[str], rows: list[dict[str, str]], source_file: str) -> None:
    cols = [snake(h) for h in header] + ["_dataset_id", "_source_file", "_source_modified", "_loaded_at", "_row_num"]
    sql = f"INSERT INTO raw.[{table}] ({', '.join(f'[{c}]' for c in cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for i, row in enumerate(rows):
        values = [row.get(h, "") for h in header] + ["synthetic-test", source_file, "test", now, BASE_ROW + i]
        cur.execute(sql, tuple(values))


def _hrrp(fid: str, **over: str) -> dict[str, str]:
    row = {"Facility Name": "SYNTHETIC TEST HOSPITAL", "Facility ID": fid, "State": "ZZ", "Measure Name": "READM-30-AMI-HRRP",
           "Number of Discharges": "30", "Footnote": "", "Excess Readmission Ratio": "1.0500", "Predicted Readmission Rate": "10.0",
           "Expected Readmission Rate": "9.5", "Number of Readmissions": "12", "Start Date": "07/01/2021", "End Date": "06/30/2024"}
    row.update(over)
    return row


def _hgi(fid: str, **over: str) -> dict[str, str]:
    row = {"Facility ID": fid, "Facility Name": "SYNTHETIC TEST HOSPITAL", "Address": "1 TEST ST", "City/Town": "TESTVILLE", "State": "ZZ",
           "ZIP Code": "54401", "County/Parish": "TEST", "Telephone Number": "(000) 000-0000", "Hospital Type": "Acute Care Hospitals",
           "Hospital Ownership": "Proprietary", "Emergency Services": "Yes", "Meets criteria for birthing friendly designation": "",
           "Hospital overall rating": "3", "Hospital overall rating footnote": ""}
    row.update(over)
    return row


def _table_counts() -> dict[str, int]:
    with db.connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT TABLE_SCHEMA, TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'BASE TABLE' "
                    "AND TABLE_SCHEMA IN ('raw', 'stg', 'dw') ORDER BY 1, 2")
        tables = [f"{s}.{t}" for s, t in cur.fetchall()]
        counts = {}
        for t in tables:
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            counts[t] = cur.fetchone()[0]
        return counts


@pytest.fixture(scope="module", autouse=True)
def database_unchanged_by_this_module():
    """Every raw/stg/dw table has the same rows after this module as before: the rollbacks hold."""
    before = _table_counts()
    yield
    after = _table_counts()
    assert after == before, {k: (before.get(k), after.get(k)) for k in set(before) | set(after) if before.get(k) != after.get(k)}


@pytest.fixture
def txn():
    """One non-autocommit connection; whatever the test does is rolled back."""
    conn = db.connect(autocommit=False)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


def _rerun_staging(conn) -> None:
    for name in STG_FILES:
        run_file(conn, SQL_DIR / "20_stg" / name, verbose=False)


def test_rejects_and_padding_on_synthetic_rows(txn):
    cur = txn.cursor()
    cur.execute("SELECT COUNT(*) FROM stg.hrrp")
    before = cur.fetchone()[0]
    _insert(cur, "hrrp", HRRP_COLS, [
        _hrrp("9Z991"),                                            # 5 chars -> padded to 09Z991 (R2)
        _hrrp("9Z99002"),                                          # 7 chars -> facility_id_too_long
        _hrrp("9Z-993"),                                           # bad character -> facility_id_invalid_chars
        _hrrp("9Z9904", **{"Start Date": "13/40/2021"}),           # bad date -> start_date_invalid (R4)
        _hrrp("9Z9905", **{"Number of Discharges": "1.2.3"}),      # malformed number -> unparseable (R5)
        _hrrp("9Z9906", **{"Measure Name": "READM-30-XYZ-HRRP"}),  # unknown condition -> measure_not_recognised (R6)
        _hrrp("9Z9907", **{"Measure Name": "MORT-30-AMI-HRRP"}),   # mortality look-alike -> measure_not_recognised (R6)
        _hrrp("9Z9908", **{"Excess Readmission Ratio": "1.00004"}),  # more decimals than DECIMAL(6,4) -> precision_exceeds
        _hrrp("9Z9909", **{"Number of Readmissions": "Too Few to Report", "Number of Discharges": "N/A"}),  # sentinels -> NULL + reason (R3)
    ], "FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv")
    _insert(cur, "hgi", HGI_COLS, [
        _hgi("9Z991"),                                             # padded
        _hgi("9Z9902", **{"ZIP Code": "54401-1234"}),              # ZIP+4 -> 54401 (R8)
        _hgi("9Z9903", **{"ZIP Code": "5440A"}),                   # non-digit ZIP -> zip_invalid
        _hgi("9Z9904", **{"Hospital overall rating": "7"}),        # out of range -> rating_out_of_range
        _hgi("9Z9905", **{"Emergency Services": "Maybe"}),         # -> emergency_services_unrecognised (R10)
        _hgi("9Z9906", **{"Hospital Type": "Critical Access Hospitals"}),  # is_critical_access 1, chars 3-4 not 13 -> ccn_type_agrees 0
    ], "Hospital_General_Information_2.csv")
    _rerun_staging(txn)

    cur.execute("SELECT facility_id, discharges, discharges_reason, readmissions, readmissions_reason FROM stg.hrrp WHERE facility_id LIKE '%9Z99%' ORDER BY 1")
    staged = cur.fetchall()
    assert [r[0] for r in staged] == ["09Z991", "9Z9909"], staged
    assert staged[1][1:] == (None, "not_available", None, "too_few_to_report")
    cur.execute("SELECT facility_id_raw, reject_reason FROM stg.reject_hrrp WHERE _row_num >= %s ORDER BY _row_num", (BASE_ROW,))
    rejects = dict(cur.fetchall())
    assert rejects == {
        "9Z99002": "facility_id_too_long",
        "9Z-993": "facility_id_invalid_chars",
        "9Z9904": "start_date_invalid",
        "9Z9905": "unparseable:number_of_discharges",
        "9Z9906": "measure_not_recognised",
        "9Z9907": "measure_not_recognised",
        "9Z9908": "precision_exceeds:excess_readmission_ratio",
    }, rejects
    cur.execute("SELECT COUNT(*) FROM raw.hrrp")
    raw_n = cur.fetchone()[0]
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.hrrp) + (SELECT COUNT(*) FROM stg.reject_hrrp)")
    assert cur.fetchone()[0] == raw_n == before + 9  # R12 still reconciles with the synthetic rows in

    cur.execute("SELECT facility_id, zip_code, is_critical_access, ccn_type_agrees FROM stg.hgi WHERE facility_id LIKE '%9Z99%' ORDER BY 1")
    hgi = cur.fetchall()
    assert hgi == [("09Z991", "54401", False, True), ("9Z9902", "54401", False, True), ("9Z9906", "54401", True, False)], hgi
    cur.execute("SELECT facility_id_raw, reject_reason FROM stg.reject_hgi WHERE _row_num >= %s ORDER BY _row_num", (BASE_ROW,))
    assert dict(cur.fetchall()) == {"9Z9903": "zip_invalid", "9Z9904": "rating_out_of_range", "9Z9905": "emergency_services_unrecognised"}


def test_unknown_sentinel_fails_the_transform(txn):
    cur = txn.cursor()
    _insert(cur, "hrrp", HRRP_COLS, [_hrrp("9Z9910", **{"Excess Readmission Ratio": "Not Reported"})],
            "FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv")
    with pytest.raises(SystemExit) as exc:
        _rerun_staging(txn)
    assert "sentinel_map" in str(exc.value) and "Not Reported" in str(exc.value)


def test_duplicate_natural_key_fails_readably(txn):
    cur = txn.cursor()
    _insert(cur, "hrrp", HRRP_COLS, [_hrrp("9Z9911"), _hrrp("9Z9911")], "FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv")
    with pytest.raises(SystemExit) as exc:
        _rerun_staging(txn)
    assert "duplicate natural key (R9)" in str(exc.value) and "9Z9911" in str(exc.value)


def test_no_synthetic_row_survives(db):
    """Runs after the tests above in file order; the module fixture also compares every table's row count."""
    assert db.scalar("SELECT COUNT(*) FROM stg.reject_hrrp WHERE _row_num >= 9000000") == 0
    assert db.scalar("SELECT COUNT(*) FROM raw.hrrp WHERE _row_num >= 9000000") == 0
    assert db.scalar("SELECT COUNT(*) FROM stg.hrrp") == db.scalar("SELECT COUNT(*) FROM raw.hrrp") - db.scalar("SELECT COUNT(*) FROM stg.reject_hrrp")
