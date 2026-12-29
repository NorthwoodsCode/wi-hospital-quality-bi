"""Statements the hand-written docs make about the data (README limitations, METHODOLOGY M10, DEVIATIONS D39,
the build sheet) are checked here, so a CMS release that changes the facts fails the build instead of leaving
stale prose (C4). Each test names the sentence it protects."""

from __future__ import annotations

import pytest

INPATIENT_PATTERNS = ("READM[_]30[_]%", "EDAC[_]30[_]%", "Hybrid[_]HWR")


def _inpatient_filter() -> str:
    return " OR ".join(f"m.measure_id LIKE '{p}'" for p in INPATIENT_PATTERNS)


def test_inpatient_unplanned_measures_publish_no_category(db):
    """D39 / README: 'CMS publishes the comparison category for the four outpatient measures only'."""
    if not db.exists("dw.fact_unplanned_visit"):
        pytest.skip("Phase 5 facts not built yet")
    n = db.scalar(f"SELECT COUNT(*) FROM dw.fact_unplanned_visit f JOIN dw.dim_measure m ON m.measure_key = f.measure_key "
                  f"WHERE ({_inpatient_filter()}) AND f.comparison_category <> 'not_available'")
    assert n == 0, (f"{n} inpatient unplanned-visit rows now carry a published comparison category; "
                    "rewrite D39, README 'Limitations', METHODOLOGY M10, build sheet page 2 visual 6 and the Q09 header")
    op = db.scalar("SELECT COUNT(*) FROM dw.fact_unplanned_visit f JOIN dw.dim_measure m ON m.measure_key = f.measure_key "
                   "WHERE m.measure_id LIKE 'OP[_]%' AND f.comparison_category IN ('better', 'no_different', 'worse')")
    assert op > 0, "no outpatient row carries a published category; the docs say the four OP measures do"


def test_inpatient_unplanned_measures_publish_no_interval(db):
    """D39 / build sheet: the inpatient rows carry the score and the counts but no lower/higher estimate."""
    if not db.exists("dw.fact_unplanned_visit"):
        pytest.skip("Phase 5 facts not built yet")
    n = db.scalar(f"SELECT COUNT(*) FROM dw.fact_unplanned_visit f JOIN dw.dim_measure m ON m.measure_key = f.measure_key "
                  f"WHERE ({_inpatient_filter()}) AND (f.lower_estimate IS NOT NULL OR f.higher_estimate IS NOT NULL)")
    assert n == 0, f"{n} inpatient unplanned-visit rows now carry an interval; rewrite D39 and the build sheet page 2 note"
    families = db.scalar("SELECT COUNT(DISTINCT measure_family) FROM dw.dim_measure")
    assert families >= 2
