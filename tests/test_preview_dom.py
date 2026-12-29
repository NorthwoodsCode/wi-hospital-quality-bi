"""What a viewer sees on the rendered preview, checked in a headless Chrome (tests/preview_dom.py).

The committed page must render each page without a script error, say what it is, and compute the findings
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
    rated = [r for r in reported if r["excess_readmission_ratio"] != ""]
    above = sum(1 for r in rated if float(r["excess_readmission_ratio"]) > 1)
    at = sum(1 for r in rated if float(r["excess_readmission_ratio"]) == 1)
    below = sum(1 for r in rated if float(r["excess_readmission_ratio"]) < 1)
    with_count = sum(1 for r in reported if r["discharges"] != "")
    state_median = {r["state_peer_median"] for r in rows if r["state_peer_median"] != ""}
    assert len(state_median) == 1, "one state median per measure and year"
    text = text_of(dom(committed_page(), "#page=1&measure=HF", chrome=chrome))
    assert f"{above} of {len(rated)} reporting hospitals are above expected (ratio above 1.0)" in text
    assert f"{at} at expected (exactly 1.0), {below} below." in text
    assert f"low-volume results excluded (M3), is {float(state_median.pop()):.4f}" in text   # the value is its own element; no period follows in the flattened text
    assert f"{with_count} of {len(reported)} reported ratios have a published discharge count; {len(reported) - with_count} withheld" in text
    assert f"readmissions measured over {reported[0]['period_label']}" in text


def test_findings_follow_the_system_filter(chrome):
    """The counts are recomputed for the hospitals the system filter keeps; the state median stays the warehouse value."""
    fy = _current_fy()
    hospitals = read_csv("vw_hospital")
    systems = sorted({r["health_system"] for r in hospitals})
    if len(systems) <= 1:
        pytest.skip("one system in the data; the system filter is disabled")
    rows = _hf_rows(read_csv("vw_hrrp_scorecard"), fy)
    by_system = {}
    for s in systems:
        ids = {r["hospital_id"] for r in hospitals if r["health_system"] == s}
        by_system[s] = [r for r in rows if r["hospital_id"] in ids and r["excess_readmission_ratio"] != ""]
    system = max(systems, key=lambda s: len(by_system[s]))   # the system with the most rated HF rows
    rated = by_system[system]
    above = sum(1 for r in rated if float(r["excess_readmission_ratio"]) > 1)
    text = text_of(dom(committed_page(), f"#page=1&measure=HF&system={system}", chrome=chrome))
    assert f"{above} of {len(rated)} reporting hospital" in text
    assert f"{len({r['hospital_id'] for r in hospitals if r['health_system'] == system})}" in text   # hospitals in scope tile


def test_a_ratio_of_exactly_one_sits_at_expected_not_above(chrome, tmp_path):
    fy = _current_fy()
    exports = exports_copy(tmp_path)
    base = _hf_rows(read_csv("vw_hrrp_scorecard"), fy)
    reported = [r for r in base if r["reported_flag"] == "1"]
    target = max(reported, key=lambda r: float(r["excess_readmission_ratio"]))["hospital_id"]   # the highest ratio becomes exactly 1.0 (synthetic cell)
    already_at = sum(1 for r in reported if float(r["excess_readmission_ratio"]) == 1 and r["hospital_id"] != target)
    above_before = sum(1 for r in reported if float(r["excess_readmission_ratio"]) > 1)
    assert above_before > 0, "the case needs a ratio above 1.0 to move"

    def patch(rows):   # only the ratio moves; the flag is left stale at 1, and the page must follow the ratio
        for r in rows:
            if r["hospital_id"] == target and r["condition_code"] == "HF" and r["program_fy"] == str(fy):
                r["excess_readmission_ratio"] = "1.0000"
        return rows

    patch_csv(exports, "vw_hrrp_scorecard", patch)
    markup = dom(render_page(exports, tmp_path), "#page=1&measure=HF", chrome=chrome)
    text = text_of(markup)
    assert f"{above_before - 1} of {len(reported)} reporting hospitals are above expected" in text
    assert f"{already_at + 1} at expected (exactly 1.0)" in text
    page3 = text_of(dom(render_page(exports, tmp_path), "#page=3", chrome=chrome))
    assert re.search(r"does not hold\s+excess_flag equals ratio > 1.0", page3), "the stale flag must fail the live check"


def test_a_reported_row_without_a_ratio_and_a_flag_on_an_unreported_row_are_counted_apart(chrome, tmp_path):
    fy = _current_fy()
    exports = exports_copy(tmp_path)
    base = _hf_rows(read_csv("vw_hrrp_scorecard"), fy)
    reported = [r for r in base if r["reported_flag"] == "1"]
    unreported = [r for r in base if r["reported_flag"] != "1"]
    if not unreported:
        pytest.skip("every HF row reports; nothing to flag")
    blank_one = min(reported, key=lambda r: float(r["excess_readmission_ratio"]))["hospital_id"]   # a below-expected row loses its ratio (synthetic cell)
    flag_one = unreported[0]["hospital_id"]
    above = sum(1 for r in reported if float(r["excess_readmission_ratio"]) > 1)
    below = sum(1 for r in reported if float(r["excess_readmission_ratio"]) < 1) - 1

    def patch(rows):
        for r in rows:
            if r["condition_code"] == "HF" and r["program_fy"] == str(fy):
                if r["hospital_id"] == blank_one:
                    r["excess_readmission_ratio"] = ""
                if r["hospital_id"] == flag_one:
                    r["excess_flag"] = "1"   # a stale flag on a row with no ratio (synthetic cell)
        return rows

    patch_csv(exports, "vw_hrrp_scorecard", patch)
    text = text_of(dom(render_page(exports, tmp_path), "#page=1&measure=HF", chrome=chrome))
    assert f"{above} of {len(reported) - 1} reporting hospitals are above expected" in text
    assert f"{below} below; 1 reported without a published ratio." in text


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

    raw_off = sources[2]

    def patch(rows):
        out = []
        for r in rows:
            if r["source"] == gone and r["layer"] == "dw_reject":
                continue   # the count is missing, not zero (synthetic gap)
            if r["source"] == changed and r["layer"] == "dw":
                r["rows"] = str(int(r["rows"]) + 7)   # synthetic cell
            if r["source"] == raw_off and r["layer"] == "stg":
                r["rows"] = str(int(r["rows"]) + 3)   # synthetic cell: the first identity breaks
            out.append(r)
        return out

    patch_csv(exports, "vw_data_quality", patch)
    markup = dom(render_page(exports, tmp_path), "#page=3", chrome=chrome)
    text = text_of(markup)
    assert "Check unavailable" in text and "no dw_reject count in the file" in text
    assert "Counts do not reconcile" in text and "stg − (dw + rejects) = -7" in text
    assert "raw − (stg + rejects) = -3" in text
    assert re.search(r"does not hold\s+Rows by layer", text), "the live check must fail when a source cannot be reconciled"
    committed = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    assert "Check unavailable" not in committed and "Counts do not reconcile" not in committed
    assert re.search(r"holds\s+Rows by layer", committed)
    counts = {}
    for r in read_csv("vw_data_quality"):
        counts.setdefault(r["source"], {})[r["layer"]] = int(r["rows"])
    with_rejects = [s for s, c in counts.items() if c.get("stg_reject", 0) + c.get("dw_reject", 0) > 0]
    clean = [s for s in counts if s not in with_rejects]
    assert with_rejects and clean, "the case needs both kinds of source"
    assert committed.count("Review rejected rows") == len(with_rejects)
    assert committed.count("All rows accounted for") == len(clean)


def test_a_flipped_match_flag_fails_the_tolerance_check(chrome, tmp_path, demo):
    exports = exports_copy(tmp_path)
    rows = [r for r in read_csv("vw_penalty") if r["recompute_matches"] != ""]
    assert rows, "the case needs a recomputable row"
    victim = (rows[0]["hospital_id"], rows[0]["program_fy"])

    def patch(rows):
        for r in rows:
            if (r["hospital_id"], r["program_fy"]) == victim:
                r["recompute_matches"] = "0" if r["recompute_matches"] == "1" else "1"   # synthetic cell: the flag contradicts the residual
        return rows

    patch_csv(exports, "vw_penalty", patch)
    text = text_of(dom(render_page(exports, tmp_path), "#page=3", chrome=chrome))
    assert re.search(r"does not hold\s+recompute_matches agrees", text)
    committed = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    assert re.search(r"holds\s+recompute_matches agrees", committed)


def test_recompute_card_shows_the_exported_tolerance(chrome, demo):
    text = text_of(dom(committed_page(), f"#page=2&hospital={demo}", chrome=chrome))
    tolerance = settings()["penalty_recompute_tolerance_pct"]
    assert f"the configured tolerance is {tolerance:.4f} percentage points (vw_scope_settings.csv)" in text
    newest = max(int(r["program_fy"]) for r in read_csv("vw_penalty"))
    row = next(r for r in read_csv("vw_penalty") if r["hospital_id"] == demo and int(r["program_fy"]) == newest)
    expected = "Cannot recompute" if row["penalty_recomputed_pct"] == "" else "Within tolerance" if row["recompute_matches"] == "1" else "Outside tolerance"
    assert expected in text
    if expected != "Cannot recompute":
        residual = float(row["recompute_residual_pct"])
        assert f"recomputed minus published = {residual:+.4f} percentage points" in text
    assert "Illustrative payment impact: the published reduction on an amount you enter" in text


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
