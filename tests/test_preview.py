"""The rendered dashboard preview (bi/preview/index.html) is generated from exports/ and stays in step with them.

`hqbi preview` embeds trimmed, typed copies of the committed exports in one static page that lays out the build
sheet's three pages (DEVIATIONS D67). These tests need no database: they read exports/ and the committed page.
The committed page must equal a fresh render (a stale preview is a failure, not a warning, because the page is
published), every value must keep its type (a CCN stays text), and the page must say what it is.
"""

from __future__ import annotations

import csv
import re
import struct

import pytest

from hqbi.config import EXPORTS_DIR, REPO_ROOT
from hqbi.preview import (
    DATA_TOKEN,
    PREVIEW_PATH,
    SCREENSHOTS_DIR,
    TABLES,
    VIEWPORTS,
    PreviewError,
    build_payload,
    demo_hospital,
    render_html,
    screenshot_targets,
    typed,
)

README = REPO_ROOT / "README.md"


@pytest.fixture(scope="module")
def payload() -> dict:
    return build_payload()


def _csv_rows(stem: str) -> list[dict[str, str]]:
    with (EXPORTS_DIR / f"{stem}.csv").open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _decoded(table: dict) -> list[dict]:
    """Rows as the page sees them after it expands the dictionary-coded columns."""
    out = []
    for row in table["rows"]:
        rec = {}
        for i, column in enumerate(table["columns"]):
            value = row[i]
            if column in table["dict"] and value is not None:
                value = table["dict"][column][value]
            rec[column] = value
        out.append(rec)
    return out


def test_payload_row_counts_match_the_exports(payload):
    for name, (stem, _columns, row_filter) in TABLES.items():
        rows = _csv_rows(stem)
        expected = [r for r in rows if row_filter is None or all(r[k] == v for k, v in row_filter.items())]
        assert len(payload["tables"][name]["rows"]) == len(expected), name
        assert payload["sources"][stem]["rows"] == len(rows), stem


def test_values_round_trip_through_typing_and_dictionaries(payload):
    for name, (stem, columns, row_filter) in TABLES.items():
        rows = _csv_rows(stem)
        expected = [r for r in rows if row_filter is None or all(r[k] == v for k, v in row_filter.items())]
        got = _decoded(payload["tables"][name])
        for src, dst in zip(expected, got, strict=True):
            for column in columns:
                text = src[column]
                value = dst[column]
                if text == "":
                    assert value is None, (name, column)
                elif isinstance(value, (int, float)):
                    assert float(value) == float(text), (name, column, text)
                else:
                    assert value == text, (name, column)


def test_identifiers_stay_text_and_bad_numbers_fail_loudly():
    assert typed("hospital_id", "052001", "x") == "052001"
    assert typed("discharges", "1234", "x") == 1234
    assert typed("excess_readmission_ratio", "1.0421", "x") == pytest.approx(1.0421)
    assert typed("program_fy", "", "x") is None
    with pytest.raises(PreviewError):
        typed("discharges", "1,234", "vw_x.csv row 3")
    with pytest.raises(PreviewError):
        typed("score", "Not Available", "vw_x.csv row 3")


def test_committed_preview_equals_a_fresh_render(payload):
    assert PREVIEW_PATH.exists(), "bi/preview/index.html is missing; run `make preview` and commit"
    fresh = render_html(payload)
    assert PREVIEW_PATH.read_text(encoding="utf-8") == fresh, "bi/preview/index.html differs from exports/; run `make preview` and commit"


def test_preview_says_what_it_is_and_embeds_data_safely():
    html = PREVIEW_PATH.read_text(encoding="utf-8")
    assert DATA_TOKEN not in html
    lower = html.lower()
    for phrase in ("rendered preview", "not the dashboard file", "a rendered preview of the build sheet, not the dashboard file", "make preview", "not affiliated with or endorsed by cms"):
        assert phrase in lower, phrase
    start = html.index('<script id="hqbi-data" type="application/json">') + len('<script id="hqbi-data" type="application/json">')
    end = html.index("</script>", start)
    assert "</" not in html[start:end], "a data value could close the JSON script element"
    assert "DASHBOARD_BUILD_SHEET.md" in html


def test_settings_row_ties_the_page_to_the_run_that_wrote_the_exports(payload):
    """One row of thresholds from the same run as the other exports; the page reads the M12 tolerance from it."""
    table = payload["tables"]["settings"]
    assert len(table["rows"]) == 1
    row = dict(zip(table["columns"], table["rows"][0], strict=True))
    from hqbi.config import settings

    cfg = settings()
    assert row["penalty_recompute_tolerance_pct"] == pytest.approx(cfg["penalty_recompute_tolerance_pct"])
    assert row["low_volume_threshold"] == cfg["low_volume_threshold"]
    assert row["min_peers_for_z"] == cfg["min_peers_for_z"]
    assert row["outlier_fence_multiplier"] == pytest.approx(cfg["outlier_fence_multiplier"])
    assert row["method_break_after_fy"] == cfg["method_break_after_fy"]
    assert row["states"] == ",".join(sorted(cfg["states"]))
    assert row["current_hrrp_fy"] == max(int(r["program_fy"]) for r in _csv_rows("vw_hrrp_scorecard"))


def test_demo_hospital_is_the_first_by_name_with_rows_in_every_source(payload):
    rows = _csv_rows("vw_hospital")
    flags = ("has_hrrp_rows", "has_unplanned_rows", "has_penalty_rows", "has_hcahps_rows", "has_mspb_rows")
    full = sorted((r for r in rows if all(r[f] == "1" for f in flags)), key=lambda r: (r["hospital_name"], r["hospital_id"]))
    assert demo_hospital(payload) == full[0]["hospital_id"]
    targets = screenshot_targets(payload)
    assert [t[0] for t in targets] == ["page1.png", "page2.png", "page3.png"]
    assert f"hospital={full[0]['hospital_id']}" in targets[1][1]


def test_screenshots_are_renders_of_the_preview_at_the_declared_viewports(payload):
    for name, _fragment, width, height in screenshot_targets(payload):
        path = SCREENSHOTS_DIR / name
        assert path.exists(), f"{path.relative_to(REPO_ROOT)} is missing; run `make screenshots`"
        head = path.read_bytes()[:24]
        assert head[:8] == b"\x89PNG\r\n\x1a\n", name
        w, h = struct.unpack(">II", head[16:24])
        assert (w, h) == (width, height), (name, w, h)
    assert set(VIEWPORTS) == {1, 2, 3}


def test_readme_shows_page_one_and_labels_it_a_preview():
    text = README.read_text(encoding="utf-8")
    assert "bi/screenshots/page1.png" in text
    top = text[: text.index("<!-- hqbi:status:start -->")]
    assert re.search(r"rendered.{0,40}preview", top, re.I | re.S), "the README's top must call the image a rendered preview"
    assert "bi/preview/" in text and "make preview" in text


def test_page_is_self_contained():
    """The rendered page loads nothing from the network: no external script, style, font, image or import (D78)."""
    html = PREVIEW_PATH.read_text(encoding="utf-8")
    urls = set(re.findall(r"https?://[^\s\"'<)]+", html))
    assert urls <= {"http://www.w3.org/2000/svg"}, urls
    assert not re.search(r"<script[^>]+src=", html) and not re.search(r"<link[^>]+href=", html) and "@import" not in html and "url(" not in html

