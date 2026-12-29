"""hqbi.seedmap helpers on SYNTHETIC inputs (BUILD_SPEC §0 rule 5: made-up ids and names, test-only)."""

from __future__ import annotations

import pytest

from hqbi.seedmap import MAP_HEADERS, diff_rows, normalise_ccn, read_ahrq_linkage, read_csv_rows, validate_overrides


@pytest.mark.parametrize("raw, expected", [
    ("520001", "520001"), (" 52001 ", "052001"), ("5130f", "05130F"), ("520001.0", "520001"), ("1234", "001234"),
    ("", ""), ("1234567", "1234567"),
])
def test_normalise_ccn(raw, expected):
    assert normalise_ccn(raw) == expected


def _row(**over):
    row = {"facility_id": "529901", "facility_name": "", "health_system_name": "Synthetic Health", "mapping_source": "owner_review",
           "source_url": "", "verified_date": "2026-12-28", "note": ""}
    row.update(over)
    return row


def test_validate_overrides_accepts_a_good_row(tmp_path):
    out = validate_overrides([_row(facility_id=" 29901 ")], tmp_path / "o.csv")
    assert list(out) == ["029901"]


@pytest.mark.parametrize("rows, message", [
    ([_row(), _row()], "appears twice"),
    ([_row(facility_id="1234567")], "six-character"),
    ([_row(health_system_name="Unreviewed")], "other than 'Unreviewed'"),
    ([_row(mapping_source="ahrq_2023")], "mapping_source"),
    ([_row(health_system_name="Independent", mapping_source="name_heuristic")], "Independent"),
    ([_row(verified_date="12/28/2026")], "YYYY-MM-DD"),
    ([_row(verified_date="")], "need a verified_date"),
])
def test_validate_overrides_rejects(rows, message, tmp_path):
    with pytest.raises(SystemExit) as exc:
        validate_overrides(rows, tmp_path / "o.csv")
    assert message in str(exc.value)


def test_read_csv_rows_rejects_ragged_rows(tmp_path):
    p = tmp_path / "o.csv"
    p.write_text(",".join(MAP_HEADERS) + "\n529901,,Synthetic Health,owner_review,,2026-12-28,,extra\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        read_csv_rows(p, MAP_HEADERS)
    assert "fields" in str(exc.value)


def test_read_ahrq_linkage_aliases_and_duplicates(tmp_path):
    p = tmp_path / "chsp-hospital-linkage-2023.csv"
    p.write_text("Compendium ID,CCN,Health Sys ID,Health Sys Name\n"
                 "1,52001,,\n"            # five digits, no system -> padded, kept only until a named row appears
                 "2,52001.0,S1,Synthetic System A\n"
                 "3,05130f,S2,Synthetic System B\n"
                 "4,529999,,\n", encoding="utf-8")
    link = read_ahrq_linkage(p)
    assert link == {"052001": ("S1", "Synthetic System A"), "05130F": ("S2", "Synthetic System B"), "529999": ("", "")}


def test_read_ahrq_linkage_fails_loudly_on_unknown_columns(tmp_path):
    p = tmp_path / "linkage.csv"
    p.write_text("provider,system\n1,2\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        read_ahrq_linkage(p)
    assert "CCN" in str(exc.value)


def test_diff_rows_reports_added_removed_changed():
    old = [_row(facility_id="529901"), _row(facility_id="529902")]
    new = [_row(facility_id="529902", health_system_name="Other Synthetic"), _row(facility_id="529903")]
    lines = diff_rows(old, new)
    assert [l.strip()[0] for l in lines] == ["-", "~", "+"]
    assert "health_system_name" in lines[1]
