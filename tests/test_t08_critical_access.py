"""T8 (warn): no critical access hospital appears in fact_hrrp; if any do, report them (M8)."""

from __future__ import annotations

import warnings

import pytest


@pytest.mark.warn
def test_t08_no_critical_access_in_fact_hrrp(db):
    if not db.exists("dw.fact_hrrp"):
        pytest.skip("dw not built yet")
    rows = db.rows("SELECT h.facility_id, h.state, COUNT(*) FROM dw.fact_hrrp f JOIN dw.dim_hospital h ON h.hospital_key = f.hospital_key "
                   "WHERE h.is_critical_access = 1 GROUP BY h.facility_id, h.state ORDER BY 1")
    if rows:
        warnings.warn(f"T8: {len(rows)} critical access hospital(s) have HRRP rows (M8 expects none): "
                      + ", ".join(f"{fid} ({st}, {n} rows)" for fid, st, n in rows[:20]), stacklevel=1)
