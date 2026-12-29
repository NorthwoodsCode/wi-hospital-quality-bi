"""Staging rules exercised on SYNTHETIC rows (BUILD_SPEC §0 rule 5: test-only edge cases, clearly labelled).

The rows below are made up; they are appended to raw.hgi / raw.hrrp inside one transaction on one
connection, the staging SQL is re-run on that connection, the assertions run, and the transaction is
rolled back. SQL Server rolls back DDL too, so the database is byte-for-byte as before afterwards.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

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
PENALTY_STG_FILES = ["00_sentinel_map.sql", "50_stg_penalty.sql"]
PENALTY_SOURCE = "FY2027_HRRP_Supplemental_File - FR FY 2027 Tab.txt"   # the FY is parsed from this name (§6.3)
PENALTY_CONDS = ["AMI", "COPD", "HF", "pneumonia", "CABG", "THA/TKA"]


def _insert(cur, table: str, header: list[str], rows: list[dict[str, str]], source_file: str, base: int = BASE_ROW) -> None:
    cols = [snake(h) for h in header] + ["_dataset_id", "_source_file", "_source_modified", "_loaded_at", "_row_num"]
    sql = f"INSERT INTO raw.[{table}] ({', '.join(f'[{c}]' for c in cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for i, row in enumerate(rows):
        values = [row.get(h, "") for h in header] + ["synthetic-test", source_file, "test", now, base + i]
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
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.hrrp) + (SELECT COUNT(*) FROM stg.reject_hrrp)")
    before = cur.fetchone()[0]                             # staged plus rejected, whatever the real files reject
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
        _hrrp("9Z9920", **{"Excess Readmission Ratio": "."}),      # the payment files' '.' is not a PDC sentinel -> unparseable (D46 scope)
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
        "9Z9920": "unparseable:excess_readmission_ratio",
    }, rejects
    cur.execute("SELECT (SELECT COUNT(*) FROM raw.hrrp) + (SELECT COUNT(*) FROM raw.hrrp_fy2025)")   # stg.hrrp is fed by both files (D58)
    raw_n = cur.fetchone()[0]
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.hrrp) + (SELECT COUNT(*) FROM stg.reject_hrrp)")
    assert cur.fetchone()[0] == raw_n == before + 10  # R12 still reconciles with the synthetic rows in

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
    assert db.scalar("SELECT COUNT(*) FROM stg.hrrp") == db.scalar("SELECT (SELECT COUNT(*) FROM raw.hrrp) + (SELECT COUNT(*) FROM raw.hrrp_fy2025)") - db.scalar("SELECT COUNT(*) FROM stg.reject_hrrp")


def test_prior_year_file_shares_the_table_and_splits_by_fy(txn):
    """A synthetic hospital with the same measure in both files stages twice, once per program FY (D58); the
    same hospital twice within the prior-year file is a duplicate natural key."""
    cur = txn.cursor()
    _insert(cur, "hrrp", HRRP_COLS, [_hrrp("9Z9930")], "FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv")
    _insert(cur, "hrrp_fy2025", HRRP_COLS, [_hrrp("9Z9930", **{"Start Date": "07/01/2020", "End Date": "06/30/2023",
                                                                "Excess Readmission Ratio": "0.9800"})],
            "FY_2025_Hospital_Readmissions_Reduction_Program_Hospital.csv")
    _rerun_staging(txn)
    cur.execute("SELECT program_fy, excess_readmission_ratio, _source_file FROM stg.hrrp WHERE facility_id = '9Z9930' ORDER BY program_fy")
    rows = cur.fetchall()
    assert [(r[0], r[1]) for r in rows] == [(2025, Decimal("0.9800")), (2026, Decimal("1.0500"))], rows
    assert rows[0][2].startswith("FY_2025") and rows[1][2].startswith("FY_2026")
    _insert(cur, "hrrp_fy2025", HRRP_COLS, [_hrrp("9Z9931"), _hrrp("9Z9931")], "FY_2025_Hospital_Readmissions_Reduction_Program_Hospital.csv",
            base=BASE_ROW + 100)
    with pytest.raises(SystemExit) as exc:
        _rerun_staging(txn)
    assert "duplicate natural key (R9)" in str(exc.value) and "9Z9931" in str(exc.value)


def test_same_file_in_both_hrrp_tables_fails(txn):
    """Each raw HRRP table holds one file (D63), and the two tables never hold the same file: loading one file under
    both raw keys would double every row, and the staging refuses it before R9 would (D58). The transaction rolls
    the emptied prior-year table back."""
    cur = txn.cursor()
    _insert(cur, "hrrp_fy2025", HRRP_COLS, [_hrrp("9Z9932")], "FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv")
    with pytest.raises(SystemExit) as exc:          # the prior-year table now holds two file names
        _rerun_staging(txn)
    assert "other than one source file" in str(exc.value)
    cur.execute("DELETE FROM raw.hrrp_fy2025 WHERE _source_file <> 'FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv'")
    with pytest.raises(SystemExit) as exc:          # one file name, but it is the current file's
        _rerun_staging(txn)
    assert "file of the same name" in str(exc.value)


# ---- HCAHPS and MSPB (Phase 7): synthetic rows through 60_stg_hcahps.sql and 70_stg_mspb.sql ---------------------

def _headers(key: str) -> list[str]:
    from hqbi.config import datasets_config

    return datasets_config()["datasets"][key]["expected_headers"]


def _hcahps(fid: str, measure_id: str, **over: str) -> dict[str, str]:
    """A row of the survey file; the value sits in the column its id suffix names and 'Not Applicable' in the others."""
    kind = "star" if measure_id.endswith("_STAR_RATING") else "linear" if measure_id.endswith("_LINEAR_SCORE") else "percent"
    row = {"Facility ID": fid, "Facility Name": "SYNTHETIC TEST HOSPITAL", "Address": "1 TEST ST", "City/Town": "TESTVILLE", "State": "ZZ",
           "ZIP Code": "54401", "County/Parish": "TEST", "Telephone Number": "(000) 000-0000", "HCAHPS Measure ID": measure_id,
           "HCAHPS Question": "Synthetic question", "HCAHPS Answer Description": "Synthetic answer",
           "Patient Survey Star Rating": "4" if kind == "star" else "Not Applicable", "Patient Survey Star Rating Footnote": "",
           "HCAHPS Answer Percent": "75" if kind == "percent" else "Not Applicable", "HCAHPS Answer Percent Footnote": "",
           "HCAHPS Linear Mean Value": "90" if kind == "linear" else "Not Applicable",
           "Number of Completed Surveys": "300", "Number of Completed Surveys Footnote": "",
           "Survey Response Rate Percent": "25", "Survey Response Rate Percent Footnote": "",
           "Start Date": "01/01/2025", "End Date": "12/31/2025"}
    row.update(over)
    return row


def _rerun_hcahps_staging(conn) -> None:
    for name in ["00_sentinel_map.sql", "60_stg_hcahps.sql"]:
        run_file(conn, SQL_DIR / "20_stg" / name, verbose=False)


def test_hcahps_types_ranges_and_rejects_on_synthetic_rows(txn):
    cur = txn.cursor()
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.hcahps) + (SELECT COUNT(*) FROM stg.reject_hcahps)")
    before = cur.fetchone()[0]
    _insert(cur, "hcahps", _headers("hcahps"), [
        _hcahps("9Z991", "H_COMP_1_STAR_RATING"),                                            # padded; star 4 -> value 4.0
        _hcahps("9Z9941", "H_COMP_1_A_P"),                                                   # percent 75 -> value 75, direction higher
        _hcahps("9Z9941", "H_COMP_1_SN_P", **{"HCAHPS Answer Percent": "Not Available", "HCAHPS Answer Percent Footnote": "1"}),   # withheld -> NULL + reason
        _hcahps("9Z9941", "H_COMP_1_U_P"),                                                   # middle answer -> direction none
        _hcahps("9Z9941", "H_COMP_1_LINEAR_SCORE"),                                          # linear 90 -> value 90
        _hcahps("9Z9941", "H_STAR_RATING"),                                                  # the summary star is its own group
        _hcahps("9Z9942", "H_COMP_1_STAR_RATING", **{"Patient Survey Star Rating": "7"}),    # -> star_rating_out_of_range
        _hcahps("9Z9943", "H_COMP_1_A_P", **{"HCAHPS Answer Percent": "101"}),               # -> answer_percent_out_of_range
        _hcahps("9Z9944", "H_COMP_1_A_P", **{"HCAHPS Answer Percent": "12.34"}),             # -> precision_exceeds
        _hcahps("9Z9945", "H_COMP_1_STAR_RATING", **{"HCAHPS Answer Percent": "55"}),        # a number in another type's column -> value_in_unexpected_column
        _hcahps("9Z9946", "H_SOMETHING_X_Q"),                                                # unknown suffix -> measure_type_unrecognised
        _hcahps("9Z9947", "H_COMP_1_A_P", **{"Number of Completed Surveys": "1.2.3"}),       # malformed count -> unparseable
    ], "HCAHPS-Hospital.csv")
    _rerun_hcahps_staging(txn)

    cur.execute("SELECT facility_id, measure_id, measure_type, question_group, better_direction, value, value_reason, star_rating, answer_percent, linear_mean "
                "FROM stg.hcahps WHERE facility_id LIKE '%9Z99%' ORDER BY facility_id, measure_id")
    staged = {(r[0], r[1]): r[2:] for r in cur.fetchall()}
    assert set(staged) == {("09Z991", "H_COMP_1_STAR_RATING"), ("9Z9941", "H_COMP_1_A_P"), ("9Z9941", "H_COMP_1_SN_P"), ("9Z9941", "H_COMP_1_U_P"),
                           ("9Z9941", "H_COMP_1_LINEAR_SCORE"), ("9Z9941", "H_STAR_RATING")}, sorted(staged)
    assert staged[("09Z991", "H_COMP_1_STAR_RATING")] == ("star", "H_COMP_1", "higher", Decimal("4.0"), None, 4, None, None)
    assert staged[("9Z9941", "H_COMP_1_A_P")] == ("percent", "H_COMP_1", "higher", Decimal("75.0"), None, None, Decimal("75.0"), None)
    assert staged[("9Z9941", "H_COMP_1_SN_P")][:2] == ("percent", "H_COMP_1") and staged[("9Z9941", "H_COMP_1_SN_P")][2:5] == ("lower", None, "not_available")
    assert staged[("9Z9941", "H_COMP_1_U_P")][2] == "none"
    assert staged[("9Z9941", "H_COMP_1_LINEAR_SCORE")][:4] == ("linear", "H_COMP_1", "higher", Decimal("90.0"))
    assert staged[("9Z9941", "H_STAR_RATING")][:3] == ("star", "H_STAR_RATING", "higher")
    cur.execute("SELECT facility_id_raw, reject_reason FROM stg.reject_hcahps WHERE _row_num >= %s ORDER BY _row_num", (BASE_ROW,))
    assert dict(cur.fetchall()) == {
        "9Z9942": "star_rating_out_of_range",
        "9Z9943": "answer_percent_out_of_range",
        "9Z9944": "precision_exceeds:hcahps_answer_percent",
        "9Z9945": "value_in_unexpected_column:hcahps_answer_percent",
        "9Z9946": "measure_type_unrecognised",
        "9Z9947": "unparseable:number_of_completed_surveys",
    }
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.hcahps) + (SELECT COUNT(*) FROM stg.reject_hcahps), (SELECT COUNT(*) FROM raw.hcahps)")
    total, raw_n = cur.fetchone()
    assert total == raw_n == before + 12


def test_hcahps_unknown_sentinel_fails_the_transform(txn):
    cur = txn.cursor()
    _insert(cur, "hcahps", _headers("hcahps"), [_hcahps("9Z9948", "H_COMP_1_A_P", **{"HCAHPS Answer Percent": "Suppressed"})], "HCAHPS-Hospital.csv")
    with pytest.raises(SystemExit) as exc:
        _rerun_hcahps_staging(txn)
    assert "sentinel_map" in str(exc.value) and "Suppressed" in str(exc.value)


def _mspb(fid: str, **over: str) -> dict[str, str]:
    row = {"Facility ID": fid, "Facility Name": "SYNTHETIC TEST HOSPITAL", "Address": "1 TEST ST", "City/Town": "TESTVILLE", "State": "ZZ",
           "ZIP Code": "54401", "County/Parish": "TEST", "Telephone Number": "(000) 000-0000", "Measure ID": "MSPB-1",
           "Measure Name": "Synthetic spending measure", "Score": "0.98", "Footnote": "", "Start Date": "01/01/2024", "End Date": "12/31/2024"}
    row.update(over)
    return row


def _rerun_mspb_staging(conn) -> None:
    for name in ["00_sentinel_map.sql", "70_stg_mspb.sql"]:
        run_file(conn, SQL_DIR / "20_stg" / name, verbose=False)


def test_mspb_rejects_on_synthetic_rows(txn):
    cur = txn.cursor()
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.mspb) + (SELECT COUNT(*) FROM stg.reject_mspb)")
    before = cur.fetchone()[0]
    _insert(cur, "mspb", _headers("mspb"), [
        _mspb("9Z991"),                                                    # padded; 0.98 -> 0.980
        _mspb("9Z9951", **{"Score": "Not Available", "Footnote": "5"}),    # withheld -> NULL + reason
        _mspb("9Z9952", **{"Score": "0.98765"}),                           # more decimals than DECIMAL(6,3) -> precision_exceeds
        _mspb("9Z9953", **{"Score": "-1"}),                                # -> score_not_positive
        _mspb("9Z9954", **{"Score": "1.0.2"}),                             # -> unparseable
    ], "Medicare_Hospital_Spending_Per_Patient-Hospital.csv")
    _rerun_mspb_staging(txn)
    cur.execute("SELECT facility_id, score, score_reason FROM stg.mspb WHERE facility_id LIKE '%9Z99%' ORDER BY 1")
    assert cur.fetchall() == [("09Z991", Decimal("0.980"), None), ("9Z9951", None, "not_available")]
    cur.execute("SELECT facility_id_raw, reject_reason FROM stg.reject_mspb WHERE _row_num >= %s ORDER BY _row_num", (BASE_ROW,))
    assert dict(cur.fetchall()) == {"9Z9952": "precision_exceeds:score", "9Z9953": "score_not_positive", "9Z9954": "unparseable:score"}
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.mspb) + (SELECT COUNT(*) FROM stg.reject_mspb), (SELECT COUNT(*) FROM raw.mspb)")
    total, raw_n = cur.fetchone()
    assert total == raw_n == before + 5


# ---- payment adjustment file (Phase 6): the same approach on raw.penalty_fy2027 ----------------------------------

def _penalty_cols() -> list[str]:
    from hqbi.config import datasets_config

    return datasets_config()["datasets"]["penalty_fy2027"]["expected_headers"]


def _penalty(ccn: str, **over: str) -> dict[str, str]:
    row = {"Hospital CCN": ccn, "Payment adjustment factor": "0.9950", "Payment reduction percentage": "0.50%",
           "Dual proportion": "0.1234", "Peer group assignment": "3", "Neutrality modifier": "0.9628"}
    for c in PENALTY_CONDS:
        row.update({f"Number of eligible discharges for {c}": "100", f"ERR for {c}": "1.0100", f"Peer group median ERR for {c}": "1.0000",
                    f"Penalty indicator for {c}": "Y", f"DRG payment ratio for {c}": "0.0500"})
    row.update(over)
    return row


def _rerun_penalty_staging(conn) -> None:
    for name in PENALTY_STG_FILES:
        run_file(conn, SQL_DIR / "20_stg" / name, verbose=False)


def test_penalty_sentinels_thousands_and_rejects_on_synthetic_rows(txn):
    cur = txn.cursor()
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.penalty) + (SELECT COUNT(*) FROM stg.reject_penalty)")
    before = cur.fetchone()[0]                             # staged plus rejected, so the check holds whatever the real file rejects
    _insert(cur, "penalty_fy2027", _penalty_cols(), [
        _penalty("9Z991", **{                                                  # 5 chars -> padded to 09Z991 (R2)
            "Number of eligible discharges for AMI": "1,110",                  # thousands separator is a number (D49)
            "Number of eligible discharges for CABG": ".", "ERR for CABG": ".", "DRG payment ratio for CABG": ".",   # '.' -> no_eligible_discharges (D46)
            "DRG payment ratio for HF": ".",                                   # '.' with discharges present -> not_available
            "Number of eligible discharges for pneumonia": "", "ERR for pneumonia": "",   # blank cells (FY 2026 style) -> 'blank'
            "Penalty indicator for COPD": "n"}),                               # lower-case n -> 0
        _penalty("9Z9902", **{"Payment reduction percentage": "0.40%"}),      # disagrees with (1 - 0.9950) x 100 -> reject
        _penalty("9Z9903", **{"Peer group assignment": "7"}),                  # -> peer_group_invalid
        _penalty("9Z9904", **{"Payment adjustment factor": ""}),               # -> factor_missing
        _penalty("9Z9905", **{"Number of eligible discharges for AMI": "1.2.3"}),   # malformed number -> unparseable (R5)
        _penalty("9Z9906", **{"Payment adjustment factor": "0.99501"}),        # more decimals than DECIMAL(6,4) -> precision_exceeds
        _penalty("9Z9907", **{"Payment adjustment factor": "N/A"}),            # a mapped sentinel, but the factor is mandatory -> factor_missing
        _penalty("9Z9908", **{"Peer group median ERR for AMI": "1.0.1"}),      # malformed peer median -> unparseable (R5)
        _penalty("9Z9909", **{"DRG payment ratio for HF": "5%"}),              # malformed DRG ratio -> unparseable (R5)
        _penalty("9Z9914", **{"ERR for COPD": "1.00005", "Dual proportion": "0.12345"}),   # more decimals than typed -> precision_exceeds, both
    ], PENALTY_SOURCE)
    _rerun_penalty_staging(txn)

    cur.execute("SELECT facility_id, program_fy, payment_adjustment_factor, penalty_pct_published, cms_peer_group FROM stg.penalty WHERE facility_id LIKE '%9Z99%' ORDER BY 1")
    staged = cur.fetchall()
    assert [(r[0], r[1]) for r in staged] == [("09Z991", 2027)], staged
    assert staged[0][2:] == (Decimal("0.9950"), Decimal("0.50"), 3)
    cur.execute("SELECT condition_code, eligible_discharges, eligible_discharges_reason, err, err_reason, drg_payment_ratio, drg_payment_ratio_reason, penalty_indicator "
                "FROM stg.penalty_measure WHERE facility_id = '09Z991' ORDER BY condition_code")
    m = {r[0]: r[1:] for r in cur.fetchall()}
    assert set(m) == {"AMI", "CABG", "COPD", "HF", "HIPKNEE", "PN"}
    assert m["AMI"][:2] == (1110, None)
    assert m["CABG"] == (None, "no_eligible_discharges", None, "no_eligible_discharges", None, "no_eligible_discharges", True)
    assert m["HF"][4:6] == (None, "not_available")
    assert m["PN"][:4] == (None, "blank", None, "blank") and m["PN"][5] is None
    assert m["COPD"][6] is False
    cur.execute("SELECT facility_id_raw, reject_reason FROM stg.reject_penalty WHERE _row_num >= %s ORDER BY _row_num", (BASE_ROW,))
    assert dict(cur.fetchall()) == {
        "9Z9902": "reduction_pct_disagrees",
        "9Z9903": "peer_group_invalid",
        "9Z9904": "factor_missing",
        "9Z9905": "unparseable:number_of_eligible_discharges_for_ami",
        "9Z9906": "precision_exceeds:payment_adjustment_factor",
        "9Z9907": "factor_missing",
        "9Z9908": "unparseable:peer_group_median_err_for_ami",
        "9Z9909": "unparseable:drg_payment_ratio_for_hf",
        "9Z9914": "precision_exceeds:dual_proportion; precision_exceeds:err_for_copd",
    }
    cur.execute("SELECT (SELECT COUNT(*) FROM stg.penalty) + (SELECT COUNT(*) FROM stg.reject_penalty), "
                "(SELECT COUNT(*) FROM raw.penalty_fy2027) + (SELECT COUNT(*) FROM raw.penalty_fy2026)")
    total, raw_n = cur.fetchone()
    assert total == raw_n and total == before + 10         # R12 still reconciles with the synthetic rows in


def test_penalty_unknown_indicator_fails_the_transform(txn):
    cur = txn.cursor()
    _insert(cur, "penalty_fy2027", _penalty_cols(), [_penalty("9Z9910", **{"Penalty indicator for HF": "X"})], PENALTY_SOURCE)
    with pytest.raises(SystemExit) as exc:
        _rerun_penalty_staging(txn)
    assert "penalty indicator" in str(exc.value) and "'X'" in str(exc.value)


def test_penalty_unknown_sentinel_fails_the_transform(txn):
    cur = txn.cursor()
    _insert(cur, "penalty_fy2027", _penalty_cols(), [_penalty("9Z9911", **{"ERR for HF": "Pending"})], PENALTY_SOURCE)
    with pytest.raises(SystemExit) as exc:
        _rerun_penalty_staging(txn)
    assert "sentinel_map" in str(exc.value) and "Pending" in str(exc.value)


def test_penalty_duplicate_ccn_in_one_fy_fails_readably(txn):
    cur = txn.cursor()
    _insert(cur, "penalty_fy2027", _penalty_cols(), [_penalty("9Z9912"), _penalty("9Z9912")], PENALTY_SOURCE)
    with pytest.raises(SystemExit) as exc:
        _rerun_penalty_staging(txn)
    assert "duplicate natural key (R9)" in str(exc.value) and "9Z9912/2027" in str(exc.value)


def test_penalty_unparsed_fy_is_a_reject_not_a_guess(txn):
    cur = txn.cursor()
    _insert(cur, "penalty_fy2027", _penalty_cols(), [_penalty("9Z9913")], "supplemental_without_a_year.txt")
    _rerun_penalty_staging(txn)
    cur.execute("SELECT program_fy, reject_reason FROM stg.reject_penalty WHERE _row_num >= %s", (BASE_ROW,))
    assert cur.fetchall() == [(None, "program_fy_unparsed")]
