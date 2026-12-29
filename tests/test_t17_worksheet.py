"""T17: the H2 review worksheet round trip, on SYNTHETIC rows and files (made-up ids and names, test-only), with no
database. `--apply-worksheet` rejects an owner_review decision without a date or a source URL and rejects
'Unreviewed' as a decision; override rows that are not in the worksheet are kept; a second run changes nothing;
the name-group hint never reaches an override row or the map. The file paths are exercised end to end on temp
files (`apply_worksheet` with a stub map build, `write_merged_worksheet`): a spreadsheet's BOM, CRLF line ends and
quoted notes read back; every rejection names the worksheet line; a half-filled row is an error, not a skip; a
decided row that left the scope is kept in a `.bak` copy. Where a Chrome binary exists, the committed preview's
system select is disabled while the data holds one system (BUILD_SPEC_ADDENDUM Phase 9, A7).
"""

from __future__ import annotations

import csv
import re
import subprocess

import pytest

from hqbi.config import EXPORTS_DIR
from hqbi.preview import PREVIEW_PATH, PreviewError, find_chrome
from hqbi.seedmap import (
    MAP_HEADERS,
    WORKSHEET_HEADERS,
    apply_worksheet,
    merge_overrides,
    name_group_hints,
    read_worksheet,
    worksheet_rows,
    worksheet_to_overrides,
    write_merged_worksheet,
    write_worksheet,
)

HOSPITALS = [("529903", "SYNTHETIC HEALTH ST MARYS HOSPITAL", "TOWN C"), ("529901", "SYNTHETIC HEALTH MEMORIAL HOSPITAL", "TOWN A"),
             ("529902", "MEMORIAL HOSPITAL OF TOWN B", "TOWN B"), ("529904", "ST ANNES COMMUNITY HOSPITAL", "TOWN D")]
CURRENT = {"529901": {"health_system_name": "Unreviewed", "mapping_source": "none"}, "529902": {"health_system_name": "Unreviewed", "mapping_source": "none"},
           "529903": {"health_system_name": "Unreviewed", "mapping_source": "none"}, "529904": {"health_system_name": "Synthetic Other", "mapping_source": "name_heuristic"}}
LINKAGE = {"529901": ("S1", "Synthetic Health System"), "529902": ("", "")}


def _ws(fid: str, **over) -> dict[str, str]:
    row = {h: "" for h in WORKSHEET_HEADERS}
    row.update({"facility_id": fid, "facility_name": "X", "city": "Y"})
    row.update(over)
    return row


def _override(fid: str, **over) -> dict[str, str]:
    row = {"facility_id": fid, "facility_name": "", "health_system_name": "Synthetic Kept", "mapping_source": "name_heuristic",
           "source_url": "", "verified_date": "", "note": ""}
    row.update(over)
    return row


def test_name_group_hint_is_the_longest_shared_non_generic_run():
    hints = name_group_hints([n for _f, n, _c in HOSPITALS])
    assert hints["SYNTHETIC HEALTH ST MARYS HOSPITAL"] == "SYNTHETIC HEALTH"
    assert hints["SYNTHETIC HEALTH MEMORIAL HOSPITAL"] == "SYNTHETIC HEALTH"
    assert hints["MEMORIAL HOSPITAL OF TOWN B"] == ""       # MEMORIAL HOSPITAL is a run of generic words only
    assert hints["ST ANNES COMMUNITY HOSPITAL"] == ""       # ST alone is generic, and ST ANNES is shared by nobody


def test_worksheet_rows_are_sorted_filled_and_keep_decisions():
    rows, orphans = worksheet_rows(HOSPITALS, CURRENT, LINKAGE)
    assert [r["facility_id"] for r in rows] == ["529901", "529902", "529903", "529904"]
    assert rows[0]["ahrq_system"] == "Synthetic Health System" and rows[1]["ahrq_system"] == "" and rows[2]["ahrq_system"] == ""
    assert rows[3]["current_system"] == "Synthetic Other" and rows[3]["current_source"] == "name_heuristic"
    assert rows[0]["name_group_hint"] == "SYNTHETIC HEALTH" and all(r["decision_system"] == "" for r in rows)
    assert orphans == []
    decided = [dict(rows[1], decision_system="Synthetic Health System", decision_source="owner_review", source_url="https://example.invalid/x", verified_date="2026-12-29"),
               _ws("529999", decision_system="Gone", decision_source="name_heuristic")]
    again, orphans = worksheet_rows(HOSPITALS, CURRENT, LINKAGE, existing=decided)
    assert again[1]["decision_system"] == "Synthetic Health System" and again[1]["verified_date"] == "2026-12-29"
    assert again[0]["decision_system"] == ""
    assert orphans == ["529999"]
    assert worksheet_rows(HOSPITALS, CURRENT, LINKAGE, existing=again)[0] == again, "a second merge changes nothing"


def test_worksheet_file_round_trip(tmp_path):
    rows, _ = worksheet_rows(HOSPITALS, CURRENT, LINKAGE)
    path = tmp_path / "H2_REVIEW.csv"
    write_worksheet(path, rows)
    with path.open(encoding="utf-8", newline="") as fh:
        assert next(csv.reader(fh)) == WORKSHEET_HEADERS
    assert read_worksheet(path) == rows


@pytest.mark.parametrize("over, message", [
    ({"decision_system": "Synthetic Health System", "decision_source": "owner_review", "source_url": "https://example.invalid/x"}, "need a verified_date"),
    ({"decision_system": "Synthetic Health System", "decision_source": "owner_review", "verified_date": "2026-12-29"}, "need a source_url"),
    ({"decision_system": "Unreviewed", "decision_source": "owner_review", "source_url": "https://example.invalid/x", "verified_date": "2026-12-29"}, "other than 'Unreviewed'"),
    ({"decision_system": "Independent", "decision_source": "name_heuristic"}, "Independent"),
    ({"decision_system": "Synthetic Health System", "decision_source": "ahrq_2023"}, "mapping_source"),
])
def test_apply_rejects_incomplete_or_forbidden_decisions(over, message, tmp_path):
    with pytest.raises(SystemExit) as exc:
        worksheet_to_overrides([_ws("529901", name_group_hint="SYNTHETIC HEALTH", **over)], tmp_path / "H2_REVIEW.csv")
    assert message in str(exc.value)


def test_apply_keeps_other_overrides_is_idempotent_and_drops_the_hint(tmp_path):
    ws = [_ws("529901", name_group_hint="SYNTHETIC HEALTH", decision_system="Synthetic Health System", decision_source="owner_review",
              source_url="https://example.invalid/x", verified_date="2026-12-29", note="checked"),
          _ws("529902", name_group_hint="SYNTHETIC HEALTH"),
          _ws("529904", decision_system="Independent", decision_source="owner_review", source_url="https://example.invalid/y", verified_date="2026-12-29")]
    decided = worksheet_to_overrides(ws, tmp_path / "H2_REVIEW.csv")
    assert sorted(decided) == ["529901", "529904"]
    existing = [_override("529904"), _override("529950")]   # 529904 is replaced by the decision, 529950 is kept
    merged = merge_overrides(existing, decided)
    assert [r["facility_id"] for r in merged] == ["529901", "529904", "529950"]
    assert merged[1]["health_system_name"] == "Independent" and merged[1]["mapping_source"] == "owner_review"
    assert merged[2] == dict(_override("529950"))
    assert merge_overrides(merged, decided) == merged, "a second run changes nothing"
    assert all(set(r) == set(MAP_HEADERS) for r in merged)
    assert "SYNTHETIC HEALTH" not in "|".join(v for r in merged for v in r.values()), "the hint never reaches an override row"
    assert "name_group_hint" not in MAP_HEADERS


def _write_overrides(path, rows):
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=MAP_HEADERS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _stub_build(calls):
    def build(write=True):
        calls.append(write)
        return [], False
    return build


def test_apply_worksheet_end_to_end_writes_once_and_is_idempotent(tmp_path, capsys):
    ws, ov = tmp_path / "H2_REVIEW.csv", tmp_path / "health_system_overrides.csv"
    write_worksheet(ws, [_ws("529901", decision_system="Synthetic Health System", decision_source="owner_review",
                             source_url="https://example.invalid/x", verified_date="2026-12-29", note="checked, with a comma and \"quotes\""),
                         _ws("529902", name_group_hint="SYNTHETIC HEALTH")])
    _write_overrides(ov, [_override("529950")])
    calls = []
    assert apply_worksheet(ws, overrides_path=ov, build=_stub_build(calls)) is True
    rows = list(csv.DictReader(ov.open(encoding="utf-8", newline="")))
    assert [r["facility_id"] for r in rows] == ["529901", "529950"]
    assert rows[0]["note"] == 'checked, with a comma and "quotes"' and rows[0]["source_url"] == "https://example.invalid/x"
    assert "wrote" in capsys.readouterr().out
    assert apply_worksheet(ws, overrides_path=ov, build=_stub_build(calls)) is False, "a second run changes nothing"
    assert "already holds" in capsys.readouterr().out
    assert calls == [True, True], "the map is rebuilt on every apply, as `make seedmap` would"
    assert list(csv.DictReader(ov.open(encoding="utf-8", newline=""))) == rows


def test_apply_worksheet_reads_a_spreadsheet_export(tmp_path):
    """A BOM, CRLF line ends and a quoted note, as a spreadsheet saves them, read back to the same rows."""
    ws, ov = tmp_path / "H2_REVIEW.csv", tmp_path / "health_system_overrides.csv"
    row = _ws("529901", decision_system="Synthetic Health System", decision_source="name_heuristic", note='a "quoted" note, with a comma')
    text = ",".join(WORKSHEET_HEADERS) + "\r\n" + ",".join(
        f'"{row[h]}"' if "," in row[h] or '"' in row[h] else row[h] for h in WORKSHEET_HEADERS).replace('""', '"').replace('"a "quoted" note', '"a ""quoted"" note') + "\r\n"
    ws.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    assert read_worksheet(ws) == [row]
    _write_overrides(ov, [])
    assert apply_worksheet(ws, overrides_path=ov, build=_stub_build([])) is True
    rows = list(csv.DictReader(ov.open(encoding="utf-8", newline="")))
    assert rows[0]["note"] == 'a "quoted" note, with a comma' and rows[0]["health_system_name"] == "Synthetic Health System"


def test_apply_worksheet_with_no_decisions_changes_nothing(tmp_path, capsys):
    ws, ov = tmp_path / "H2_REVIEW.csv", tmp_path / "health_system_overrides.csv"
    write_worksheet(ws, [])                                    # header only
    _write_overrides(ov, [_override("529950")])
    assert apply_worksheet(ws, overrides_path=ov, build=_stub_build([])) is False
    assert "already holds every decision" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        apply_worksheet(tmp_path / "missing.csv", overrides_path=ov, build=_stub_build([]))
    assert "make worksheet" in str(exc.value)


@pytest.mark.parametrize("rows, line, message", [
    ([_ws("529901"), _ws("5299011", decision_system="Synthetic Health System", decision_source="name_heuristic")], 3, "six-character"),
    ([_ws("529901", decision_system=" ", decision_source="owner_review", source_url="https://example.invalid/x", verified_date="2026-12-29")], 2, "decision_source"),
    ([_ws("529901"), _ws("529902"), _ws("529903", decision_system="Synthetic Health System", decision_source="owner_review",
                                         source_url="https://example.invalid/x", verified_date="29/12/2026")], 4, "YYYY-MM-DD"),
    ([_ws("529901", decision_system="Synthetic Health System", decision_source="name_heuristic"),
      _ws("529902"), _ws("529901", decision_system="Synthetic Health System", decision_source="name_heuristic")], 4, "appears twice"),
    ([_ws("529901"), _ws("529902", decision_system="Synthetic Health System", decision_source="owner_review", verified_date="2026-12-29")], 3, "need a source_url"),
])
def test_apply_rejections_name_the_worksheet_line(rows, line, message, tmp_path):
    """Line numbers count the file's lines (header = 1), not the subset of decided rows."""
    ws = tmp_path / "H2_REVIEW.csv"
    write_worksheet(ws, rows)
    with pytest.raises(SystemExit) as exc:
        worksheet_to_overrides(read_worksheet(ws), ws)
    assert f"line {line}:" in str(exc.value) and message in str(exc.value), str(exc.value)


def test_a_whitespace_decision_reads_as_empty_and_a_lost_leading_zero_is_restored(tmp_path):
    # a decision_system of spaces is stripped to empty on reading: alone it is simply undecided (with other columns filled it is half-filled, below)
    ws = tmp_path / "H2_REVIEW.csv"
    write_worksheet(ws, [_ws("529901", decision_system="  ")])
    assert read_worksheet(ws)[0]["decision_system"] == "" and worksheet_to_overrides(read_worksheet(ws), ws) == {}
    # a spreadsheet that saved 052990 as 52990 (or 52990.0) gets its leading zero back, mirroring staging rule R2 (normalise_ccn)
    for mangled in ("52990", "52990.0"):
        out = worksheet_to_overrides([_ws(mangled, decision_system="Synthetic Health System", decision_source="name_heuristic")], tmp_path / "H2_REVIEW.csv")
        assert list(out) == ["052990"] and out["052990"]["facility_id"] == "052990"
    # a seven-character id is not a CCN and is rejected, not trimmed
    with pytest.raises(SystemExit) as exc:
        worksheet_to_overrides([_ws("5299011", decision_system="Synthetic Health System", decision_source="name_heuristic")], tmp_path / "H2_REVIEW.csv")
    assert "six-character" in str(exc.value)


def test_a_half_filled_row_is_an_error_not_a_skip(tmp_path):
    with pytest.raises(SystemExit) as exc:
        worksheet_to_overrides([_ws("529901"), _ws("529902", decision_source="owner_review", verified_date="2026-12-29")], tmp_path / "H2_REVIEW.csv")
    msg = str(exc.value)
    assert "line 3:" in msg and "529902" in msg and "decision_source, verified_date" in msg and "no decision_system" in msg
    # a note alone is not a decision
    assert worksheet_to_overrides([_ws("529901", note="come back to this")], tmp_path / "H2_REVIEW.csv") == {}


def test_a_wrong_header_is_rejected(tmp_path):
    ws = tmp_path / "H2_REVIEW.csv"
    ws.write_text(",".join(WORKSHEET_HEADERS[:-1] + ["notes"]) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        read_worksheet(ws)
    assert "header" in str(exc.value)


def test_merged_worksheet_keeps_a_backup_when_a_decided_row_leaves_the_scope(tmp_path, capsys):
    ws = tmp_path / "H2_REVIEW.csv"
    write_worksheet(ws, [_ws("529901", decision_system="Synthetic Health System", decision_source="name_heuristic"),
                         _ws("529998"),                                                        # undecided orphan: dropped quietly
                         _ws("529999", decision_system="Synthetic Gone", decision_source="owner_review",
                             source_url="https://example.invalid/z", verified_date="2026-12-29")])   # decided orphan: backed up
    rows = write_merged_worksheet(ws, HOSPITALS, CURRENT, LINKAGE)
    assert [r["facility_id"] for r in rows] == ["529901", "529902", "529903", "529904"]
    assert rows[0]["decision_system"] == "Synthetic Health System"
    out = capsys.readouterr()
    assert "WARNING: 1 worksheet row(s) with a decision" in out.err and "529999" in out.err and "Synthetic Gone" in out.err
    assert "1 undecided worksheet row(s) no longer in scope were dropped: 529998" in out.out
    backup = tmp_path / "H2_REVIEW.csv.bak"
    assert backup.exists() and any(r["facility_id"] == "529999" for r in read_worksheet(backup))
    assert read_worksheet(ws) == rows
    capsys.readouterr()
    assert write_merged_worksheet(ws, HOSPITALS, CURRENT, LINKAGE) == rows, "a second merge changes nothing"
    assert "WARNING" not in capsys.readouterr().err


def test_preview_system_select_is_disabled_while_the_data_holds_one_system():
    try:
        chrome = find_chrome()
    except PreviewError:
        pytest.skip("no Chrome or Chromium on PATH; the DOM check runs where make screenshots does")
    with (EXPORTS_DIR / "vw_hospital.csv").open(encoding="utf-8", newline="") as fh:
        systems = {r["health_system"] for r in csv.DictReader(fh)}
    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--window-size=1200,900", "--virtual-time-budget=5000",
           "--dump-dom", PREVIEW_PATH.resolve().as_uri() + "#page=1"]
    dom = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False).stdout
    tag = re.search(r'<select[^>]*id="f-system"[^>]*>', dom)
    assert tag, "the page 1 health-system select is missing"
    disabled = " disabled" in tag.group(0)
    assert disabled == (len(systems) <= 1), (tag.group(0), sorted(systems))
    if len(systems) <= 1:
        caption = "Health-system review pending (H2)" if systems == {"Unreviewed"} else "One system in the data."
        assert caption in dom
