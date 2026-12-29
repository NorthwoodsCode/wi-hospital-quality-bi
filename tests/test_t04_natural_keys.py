"""T4: natural keys are unique in every stg (and dw) table."""

from __future__ import annotations

STG_KEYS = {
    "hgi": ["facility_id"],
    "hrrp": ["facility_id", "measure_id", "program_fy"],
}


def test_t04_stg_natural_keys_unique(db, staged_keys):
    for key in staged_keys:
        cols = STG_KEYS[key]
        dupes = db.scalar(f"SELECT COUNT(*) FROM (SELECT {', '.join(cols)} FROM stg.[{key}] "
                          f"GROUP BY {', '.join(cols)} HAVING COUNT(*) > 1) d")
        assert dupes == 0, f"stg.{key}: {dupes} duplicated natural keys ({cols})"


def test_t04_stg_reject_row_numbers_unique(db, staged_keys):
    for key in staged_keys:
        dupes = db.scalar(f"SELECT COUNT(*) FROM (SELECT _row_num FROM stg.[reject_{key}] GROUP BY _row_num HAVING COUNT(*) > 1) d")
        assert dupes == 0
