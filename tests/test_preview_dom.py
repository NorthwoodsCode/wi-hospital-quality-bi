"""What a viewer sees on the rendered preview, checked in a headless Chrome (tests/preview_dom.py).

The committed page must render each page without its script failing, say what it is, and compute the findings
sentences, the reconciliation statuses and the recompute tolerance from the exports. Edge cases come from a
patched copy of the exports (synthetic cells, labelled here; never committed): a ratio of exactly 1.0 sits at
expected, no reporter gives "No reported results", none above gives "0 of N", a missing layer count gives
"Check unavailable" and never a pass, a changed count gives "Counts do not reconcile", a hospital outside the
chosen system is not kept selected. Skipped where no Chrome is on PATH.
"""

from __future__ import annotations

import re

import pytest

from hqbi.config import settings
from hqbi.preview import build_payload, demo_hospital

from preview_dom import chrome_or_skip, committed_page, dom, exports_copy, patch_csv, read_csv, render_error, render_page, text_of


@pytest.fixture(scope="module")
def chrome() -> str:
    return chrome_or_skip()


@pytest.fixture(scope="module")
def demo() -> str:
    return demo_hospital(build_payload())


def _hf_rows(rows, fy):
    return [r for r in rows if r["condition_code"] == "HF" and r["program_fy"] == str(fy)]


def _current_fy() -> int:
    return max(int(r["program_fy"]) for r in read_csv("vw_hrrp_scorecard"))


def test_every_page_of_the_committed_preview_renders_without_a_script_error(chrome, demo):
    page = committed_page()
    for fragment in ("#page=1", f"#page=2&hospital={demo}", "#page=3"):
        markup = dom(page, fragment, chrome=chrome)
        assert render_error(markup) is None, (fragment, render_error(markup))
        text = text_of(markup)
        assert "rendered preview" in text.lower(), fragment
        assert "Reset filters" in text, fragment


def test_findings_sentences_match_the_exports_for_the_default_selection(chrome):
    fy = _current_fy()
    rows = [r for r in _hf_rows(read_csv("vw_hrrp_scorecard"), fy)]
    hospitals = {r["hospital_id"] for r in read_csv("vw_hospital")}
    rows = [r for r in rows if r["hospital_id"] in hospitals]
    reported = [r for r in rows if r["reported_flag"] == "1"]
    above = sum(1 for r in reported if float(r["excess_readmission_ratio"]) > 1)
    at = sum(1 for r in reported if float(r["excess_readmission_ratio"]) == 1)
    below = sum(1 for r in reported if float(r["excess_readmission_ratio"]) < 1)
    with_count = sum(1 for r in reported if r["discharges"] != "")
    text = text_of(dom(committed_page(), "#page=1&measure=HF", chrome=chrome))
    assert f"{above} of {len(reported)} reporting hospitals are above expected (ratio above 1.0)" in text
    assert f"{at} at expected (exactly 1.0), {below} below." in text
    assert f"{with_count} of {len(reported)} reported ratios have a published discharge count; {len(reported) - with_count} withheld" in text
    assert f"readmissions measured over {reported[0]['period_label']}" in text


def test_a_ratio_of_exactly_one_sits_at_expected_not_above(chrome, tmp_path):
    fy = _current_fy()
    exports = exports_copy(tmp_path)
    base = _hf_rows(read_csv("vw_hrrp_scorecard"), fy)
    reported = [r for r in base if r["reported_flag"] == "1"]
    target = max(reported, key=lambda r: float(r["excess_readmission_ratio"]))["hospital_id"]   # the highest ratio becomes exactly 1.0 (synthetic cell)
    already_at = sum(1 for r in reported if float(r["excess_readmission_ratio"]) == 1 and r["hospital_id"] != target)
    above_before = sum(1 for r in reported if float(r["excess_readmission_ratio"]) > 1)

    def patch(rows):
        for r in rows:
            if r["hospital_id"] == target and r["condition_code"] == "HF" and r["program_fy"] == str(fy):
                r["excess_readmission_ratio"] = "1.0000"
                r["excess_flag"] = "0"
        return rows

    patch_csv(exports, "vw_hrrp_scorecard", patch)
    text = text_of(dom(render_page(exports, tmp_path), "#page=1&measure=HF", chrome=chrome))
    assert f"{above_before - 1} of {len(reported)} reporting hospitals are above expected" in text
    assert f"{already_at + 1} at expected (exactly 1.0)" in text


def test_no_reporter_and_none_above_are_said_plainly(chrome, tmp_path):
    fy = _current_fy()
    exports = exports_copy(tmp_path)

    def nobody_reports(rows):
        for r in rows:
            if r["condition_code"] == "HF" and r["program_fy"] == str(fy):
                r["excess_readmission_ratio"] = ""
                r["reported_flag"] = "0"
                r["excess_flag"] = ""
                r["not_reported_reason"] = "synthetic_withheld"
        return rows

    patch_csv(exports, "vw_hrrp_scorecard", nobody_reports)
    text = text_of(dom(render_page(exports, tmp_path), "#page=1&measure=HF", chrome=chrome))
    assert "No reported results for HF in this selection" in text and "synthetic_withheld" in text

    exports2 = exports_copy(tmp_path / "second")
    n = len([r for r in _hf_rows(read_csv("vw_hrrp_scorecard"), fy) if r["reported_flag"] == "1"])

    def none_above(rows):
        for r in rows:
            if r["condition_code"] == "HF" and r["program_fy"] == str(fy) and r["reported_flag"] == "1":
                r["excess_readmission_ratio"] = "0.9000"
                r["excess_flag"] = "0"
        return rows

    patch_csv(exports2, "vw_hrrp_scorecard", none_above)
    text = text_of(dom(render_page(exports2, tmp_path / "second"), "#page=1&measure=HF", chrome=chrome))
    assert f"0 of {n} reporting hospitals are above expected (ratio above 1.0): 0.0%" in text


def test_reconciliation_statuses_never_pass_on_missing_or_unequal_counts(chrome, tmp_path):
    exports = exports_copy(tmp_path)
    sources = sorted({r["source"] for r in read_csv("vw_data_quality")})
    gone, changed = sources[0], sources[1]

    def patch(rows):
        out = []
        for r in rows:
            if r["source"] == gone and r["layer"] == "dw_reject":
                continue   # the count is missing, not zero
            if r["source"] == changed and r["layer"] == "dw":
                r["rows"] = str(int(r["rows"]) + 7)
            out.append(r)
        return out

    patch_csv(exports, "vw_data_quality", patch)
    markup = dom(render_page(exports, tmp_path), "#page=3", chrome=chrome)
    text = text_of(markup)
    assert "Check unavailable" in text and "no dw_reject count in the file" in text
    assert "Counts do not reconcile" in text and "stg − (dw + rejects) = -7" in text
    assert re.search(r"does not hold\s+Rows by layer", text), "the live check must fail when a source cannot be reconciled"
    committed = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    assert "Check unavailable" not in committed and "Counts do not reconcile" not in committed
    assert re.search(r"holds\s+Rows by layer", committed)


def test_recompute_card_shows_the_exported_tolerance(chrome, demo):
    text = text_of(dom(committed_page(), f"#page=2&hospital={demo}", chrome=chrome))
    tolerance = settings()["penalty_recompute_tolerance_pct"]
    assert f"the configured tolerance is {tolerance:.4f} percentage points (vw_scope_settings.csv)" in text
    assert "Within tolerance" in text or "Outside tolerance" in text or "Cannot recompute" in text
    assert "Illustrative payment impact" in text


def test_a_hospital_outside_the_chosen_system_is_not_kept_selected(chrome, demo):
    hospitals = read_csv("vw_hospital")
    systems = sorted({r["health_system"] for r in hospitals})
    mine = next(r["health_system"] for r in hospitals if r["hospital_id"] == demo)
    others = [s for s in systems if s != mine]
    if not others:
        pytest.skip("one system in the data; nothing to exclude")
    text = text_of(dom(committed_page(), f"#page=2&hospital={demo}&system={others[0]}", chrome=chrome))
    assert "Choose a hospital above" in text
    kept = text_of(dom(committed_page(), f"#page=2&hospital={demo}&system={mine}", chrome=chrome))
    assert "Choose a hospital above" not in kept
