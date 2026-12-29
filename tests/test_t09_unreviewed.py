"""T9: no in-scope hospital has health system 'Unreviewed' (enforced when RELEASE=1, reported otherwise)."""

from __future__ import annotations

import warnings

import pytest

from hqbi.config import is_release


@pytest.mark.release
def test_t09_no_unreviewed_in_scope(db, settings):
    if not db.exists("dw.dim_hospital"):
        pytest.skip("dw not built yet")
    states = ", ".join(repr(s) for s in settings["states"])
    rows = db.rows(f"SELECT h.facility_id, h.facility_name FROM dw.dim_hospital h JOIN dw.dim_health_system s ON s.health_system_key = h.health_system_key "
                   f"WHERE h.state IN ({states}) AND s.health_system_name = N'Unreviewed' ORDER BY 1")
    if is_release():
        assert not rows, f"T9: {len(rows)} in-scope hospital(s) still 'Unreviewed' (H2): " + ", ".join(fid for fid, _ in rows)
    elif rows:
        warnings.warn(f"T9: {len(rows)} in-scope hospital(s) still 'Unreviewed'; RELEASE=1 fails on this (H2 pending)", stacklevel=1)
