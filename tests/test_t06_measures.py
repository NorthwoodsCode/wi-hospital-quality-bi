"""T6: exactly six HRRP measures; program_fy parsed from the file name and plausible."""

from __future__ import annotations

import pytest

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
    manifest_fys = {e["program_fy"] for k, e in source_manifest["datasets"].items() if k == "hrrp" or k.startswith("hrrp_fy")}
    assert manifest_fys == set(fys), f"manifest says FY {sorted(manifest_fys)}, stg has {sorted(fys)}"
    assert source_manifest["datasets"]["hrrp"]["program_fy"] == max(fys), "the catalog file is the newest program FY (D58)"
    unparsed = db.scalar("SELECT COUNT(*) FROM stg.reject_hrrp WHERE reject_reason LIKE '%program_fy_unparsed%'")
    assert unparsed == 0
    # all six measures in every program FY, and one source file per FY
    per_fy = db.rows("SELECT program_fy, COUNT(DISTINCT measure_id), COUNT(DISTINCT _source_file) FROM stg.hrrp GROUP BY program_fy")
    assert all(m == 6 and f == 1 for _, m, f in per_fy), per_fy


def test_t06_penalty_measures_cover_the_six_conditions(db):
    if not db.exists("stg.penalty_measure"):
        pytest.skip("Phase 6 staging not built yet")
    codes = {r[0] for r in db.rows("SELECT DISTINCT condition_code FROM stg.penalty_measure")}
    assert codes == {"AMI", "CABG", "COPD", "HF", "HIPKNEE", "PN"}, codes
    unmapped = db.scalar("SELECT COUNT(*) FROM (SELECT DISTINCT condition_code FROM stg.penalty_measure) c "
                         "WHERE NOT EXISTS (SELECT 1 FROM dw.dim_measure m WHERE m.measure_family = 'HRRP' AND m.condition_code = c.condition_code)")
    assert unmapped == 0, "a payment-file condition has no HRRP measure in dim_measure"
