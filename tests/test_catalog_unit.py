"""Unit checks for the resolution rule helpers (no network, no database)."""

from __future__ import annotations

import pytest

from hqbi.catalog import header_diff, program_fy_from_filename, title_passes

MUST_NOT = ["State", "National"]


@pytest.mark.parametrize(
    "title, must, ok",
    [
        ("Unplanned Hospital Visits - Hospital", ["Unplanned Hospital Visits", "Hospital"], True),
        ("Unplanned Hospital Visits - State", ["Unplanned Hospital Visits", "Hospital"], False),
        ("Unplanned Hospital Visits - National", ["Unplanned Hospital Visits", "Hospital"], False),
        ("Patient survey (HCAHPS) - Hospital", ["HCAHPS", "Hospital"], True),
        ("hospital general information", ["Hospital General Information"], True),
        ("Hospice - General Information", ["Hospital General Information"], False),
    ],
)
def test_title_passes(title, must, ok):
    assert title_passes(title, must, MUST_NOT) is ok


def test_title_rejects_dataset_specific_lookalikes():
    must = ["Unplanned Hospital Visits", "Hospital"]
    extra = MUST_NOT + ["PPS-Exempt", "Rural Emergency"]
    assert not title_passes("Complications and Unplanned Hospital Visits - PPS-Exempt Cancer Hospital - Hospital", must, extra)
    assert not title_passes("Rural Emergency Hospital Unplanned Hospital Visits - Hospital", must, extra)
    assert title_passes("Unplanned Hospital Visits - Hospital", must, extra)


def test_program_fy_from_filename():
    assert program_fy_from_filename("FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv", r"FY_(\d{4})") == 2026
    with pytest.raises(SystemExit):
        program_fy_from_filename("Hospital_Readmissions_Reduction_Program_Hospital.csv", r"FY_(\d{4})")


def test_header_diff():
    assert header_diff(["a", "b"], ["a", "b"]) == []
    assert header_diff(["b", "a"], ["a", "b"]) == ["same columns, different order"]
    assert header_diff(["a", "c"], ["a", "b"]) == ["missing: ['b']", "unexpected: ['c']"]
