"""T5: raw = stg + rejects for every source (the dw half arrives with Phase 3)."""

from __future__ import annotations

import pytest


def test_t05_raw_equals_stg_plus_rejects(db, staged_keys, source_manifest):
    for key in staged_keys:
        raw = db.scalar(f"SELECT COUNT(*) FROM raw.[{key}]")
        stg = db.scalar(f"SELECT COUNT(*) FROM stg.[{key}]")
        rej = db.scalar(f"SELECT COUNT(*) FROM stg.[reject_{key}]")
        assert raw == source_manifest["datasets"][key]["rows"], f"raw.{key}: {raw} rows landed, manifest says {source_manifest['datasets'][key]['rows']}"
        assert raw == stg + rej, f"{key}: raw {raw} <> stg {stg} + rejects {rej}"
        overlap = db.scalar(f"SELECT COUNT(*) FROM stg.[{key}] s JOIN stg.[reject_{key}] r ON r._row_num = s._row_num")
        assert overlap == 0, f"{key}: {overlap} rows are both staged and rejected"


def test_t05_stg_equals_dw_plus_rejects(db):
    if not db.exists("dw.dim_hospital"):
        pytest.skip("dw arrives with Phase 3")
