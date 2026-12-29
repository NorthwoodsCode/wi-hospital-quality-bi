"""T6: exactly six HRRP measures; program_fy parsed from the file name and plausible."""

from __future__ import annotations

from datetime import date

EXPECTED = {"READM-30-AMI-HRRP", "READM-30-CABG-HRRP", "READM-30-COPD-HRRP",
            "READM-30-HF-HRRP", "READM-30-HIPKNEE-HRRP", "READM-30-PN-HRRP"}


def test_t06_six_canonical_measures(db):
    found = {r[0] for r in db.rows("SELECT DISTINCT measure_id FROM stg.hrrp")}
    assert found == EXPECTED, f"measures differ: missing {EXPECTED - found}, unexpected {found - EXPECTED}"
    conds = {r[0] for r in db.rows("SELECT DISTINCT condition_code FROM stg.hrrp")}
    assert conds == {"AMI", "CABG", "COPD", "HF", "HIPKNEE", "PN"}


def test_t06_program_fy_parsed_and_plausible(db, source_manifest):
    fys = [r[0] for r in db.rows("SELECT DISTINCT program_fy FROM stg.hrrp")]
    assert fys, "no program_fy in stg.hrrp"
    this_year = date.today().year
    for fy in fys:
        assert 2013 <= fy <= this_year + 2, f"program_fy {fy} is outside 2013..{this_year + 2}"
    manifest_fy = source_manifest["datasets"]["hrrp"].get("program_fy")
    assert manifest_fy in fys, f"manifest says FY {manifest_fy}, stg has {fys}"
    unparsed = db.scalar("SELECT COUNT(*) FROM stg.reject_hrrp WHERE reject_reason LIKE '%program_fy_unparsed%'")
    assert unparsed == 0
