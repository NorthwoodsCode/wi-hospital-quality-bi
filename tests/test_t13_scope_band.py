"""T13 (warn): in-scope hospital count within the band in config/settings.yml."""

from __future__ import annotations

import warnings

import pytest


@pytest.mark.warn
def test_t13_in_scope_hospital_count_within_band(db, settings):
    if not db.exists("dw.dim_hospital"):
        pytest.skip("dw not built yet")
    states = ", ".join(repr(s) for s in settings["states"])
    n = db.scalar(f"SELECT COUNT(*) FROM dw.dim_hospital WHERE state IN ({states})")
    band = settings["in_scope_hospital_band"]
    assert n > 0, "no in-scope hospitals in dw.dim_hospital"
    if not band["min"] <= n <= band["max"]:
        warnings.warn(f"T13: {n} in-scope hospitals, outside the band {band['min']}..{band['max']}", stacklevel=1)
