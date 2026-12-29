"""T17: the H2 review worksheet round trip, on SYNTHETIC rows and files (made-up ids and names, test-only), with no
database. `--apply-worksheet` rejects an owner_review decision without a date or a source URL and rejects
'Unreviewed' as a decision; override rows that are not in the worksheet are kept; a second run changes nothing;
the name-group hint never reaches an override row or the map. Where a Chrome binary exists, the committed preview's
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
    merge_overrides,
    name_group_hints,
    read_worksheet,
    worksheet_rows,
    worksheet_to_overrides,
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
