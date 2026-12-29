"""Unit checks for the profiler's classification and rendering.

The CSV below is a synthetic unit-test edge case (BUILD_SPEC §0 rule 5): a handful of made-up
rows that exercise identifiers, sentinels, dates, a pipe in a value and a ragged row. It is not
hospital data and never leaves the test.
"""

from __future__ import annotations

from hqbi import profile

CSV = (
    "Facility ID,Facility Name,State,Hospital Type,Score,Footnote,Start Date,Empty\n"
    "010001,Alpha | Beta,WI,Critical Access Hospitals,1.0500,1,07/01/2021,\n"
    "01002F,Gamma,WI,Acute Care Hospitals,N/A,\"1, 29\",07/01/2021,\n"
    "520003,Delta,MN,Acute Care Hospitals,0.9870,,07/01/2021,\n"
    "520004,Short row\n"
)


def _profile(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text(CSV, encoding="utf-8")
    return profile.profile_file(p, ["Facility ID"], ["WI"], [["Score", "Footnote"]])


def test_classes_and_ragged_rows(tmp_path):
    prof = _profile(tmp_path)
    classes = {c.name: c.classify() for c in prof["columns"]}
    assert classes["Facility ID"] == "id"
    assert classes["Footnote"] == "code"
    assert classes["Score"] == "numeric"
    assert classes["Start Date"] == "date"
    assert classes["Hospital Type"] == "categorical"
    assert classes["Empty"] == "empty"
    assert prof["rows"] == 4 and prof["ragged"] == 1
    assert prof["scope_rows"] == 2 and prof["scope_facilities"] == 2
    assert prof["duplicate_keys"] == 0
    assert dict(prof["cah_ccn_34"]) == {"00": 1}


def test_sentinels_are_listed_not_hidden(tmp_path):
    prof = _profile(tmp_path)
    score = next(c for c in prof["columns"] if c.name == "Score")
    assert score.non_numeric() == [("N/A", 1)]
    assert sorted(score.numeric_values()) == ["0.9870", "1.0500"]


def test_render_is_deterministic_and_escapes_pipes(tmp_path):
    entry = {"id": "x", "title": "T", "resolved_by": "id", "modified": "2026-01-01", "released": None,
             "download_url": "https://example.invalid/t.csv", "file": "data/raw/x/t.csv", "bytes": 1,
             "sha256": "0" * 64}
    ds_cfg = {"expected_headers": CSV.splitlines()[0].split(","), "natural_key": ["Facility ID"]}
    a = profile.render_dataset("x", entry, ds_cfg, _profile(tmp_path), ["WI"])
    b = profile.render_dataset("x", entry, ds_cfg, _profile(tmp_path), ["WI"])
    assert a == b
    text = "\n".join(a)
    assert "`1, 29`" in text                      # multi-code footnote shown verbatim
    assert "Alpha | Beta" not in text             # text columns are not rendered as values
    assert profile._cell("a|b\nc") == "a\\|b c"
    assert profile._code("x`y") == "`` x`y ``"
