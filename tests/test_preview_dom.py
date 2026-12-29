"""What a viewer sees on the rendered preview, checked in a headless Chrome (tests/preview_dom.py).

The committed page must render each page without a script error, say what it is, and compute the findings
sentences, the reconciliation statuses and the recompute tolerance from the exports. Edge cases come from a
patched copy of the exports (synthetic cells, labelled here; never committed): a ratio of exactly 1.0 sits at
expected, no reporter gives "No reported results", none above gives "0 of N", a missing layer count gives
"Check unavailable" and never a pass, a changed count gives "Counts do not reconcile", a hospital outside the
chosen system is not kept selected. Skipped where no Chrome is on PATH.
"""

from __future__ import annotations

import html
import re

import pytest

from hqbi.config import settings
from hqbi.preview import build_payload, demo_hospital

from preview_dom import chrome_or_skip, committed_page, dom, exports_copy, patch_csv, read_csv, render_error, render_page, text_of, with_actions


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
    assert f"low-volume results excluded, is {float(state_median.pop()):.4f}" in text   # the value is its own element; no period follows in the flattened text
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
    page3 = text_of(dom(render_page(exports, tmp_path), "#page=3&view=technical", chrome=chrome))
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
    markup = dom(render_page(exports, tmp_path), "#page=3&view=technical", chrome=chrome)
    text = text_of(markup)
    assert "Check unavailable" in text and "no dw_reject count in the file" in text
    assert "Counts do not reconcile" in text and "stg − (dw + rejects) = -7" in text
    assert "raw − (stg + rejects) = -3" in text
    assert re.search(r"does not hold\s+Rows by layer", text), "the live check must fail when a source cannot be reconciled"
    committed = text_of(dom(committed_page(), "#page=3&view=technical", chrome=chrome))
    assert "Check unavailable" not in committed and "Counts do not reconcile" not in committed
    assert re.search(r"holds\s+Rows by layer", committed)
    assert re.search(r"holds\s+Every source is accounted for", text_of(dom(committed_page(), "#page=3", chrome=chrome))), "the Business view states the same check in words"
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
    text = text_of(dom(render_page(exports, tmp_path), "#page=3&view=technical", chrome=chrome))
    assert re.search(r"does not hold\s+recompute_matches agrees", text)
    committed = text_of(dom(committed_page(), "#page=3&view=technical", chrome=chrome))
    assert re.search(r"holds\s+recompute_matches agrees", committed)


def test_recompute_card_shows_the_exported_tolerance(chrome, demo):
    text = text_of(dom(committed_page(), f"#page=2&hospital={demo}&view=technical", chrome=chrome))
    tolerance = settings()["penalty_recompute_tolerance_pct"]
    assert f"the configured tolerance is {tolerance:.4f} percentage points (vw_scope_settings.csv)" in text
    business = text_of(dom(committed_page(), f"#page=2&hospital={demo}", chrome=chrome))
    assert f"the configured tolerance is {tolerance:.4f} percentage points" in business and "vw_scope_settings" not in business, "the Business view names no file"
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


def test_business_view_is_the_default_and_technical_is_a_switch(chrome):
    """One page, two readings (D75): Business labels by default and for an invalid view; Technical shows the sheet's
    names, ids and method references. The numbers do not change between them."""
    page = committed_page()
    business = text_of(dom(page, "#page=1&measure=HF", chrome=chrome))
    technical = text_of(dom(page, "#page=1&measure=HF&view=technical", chrome=chrome))
    invalid = text_of(dom(page, "#page=1&measure=HF&view=whatever", chrome=chrome))
    assert "Wisconsin hospital quality and Medicare payment adjustments" in business
    assert "About this report" in business and "a rendered preview of the build sheet, not the dashboard file" in business
    for label in ("Readmissions overview", "Hospital profile", "Data quality & coverage", "Condition or procedure", "Hospitals selected",
                  "Hospitals with a published ratio", "Hospitals above expected", "Median for selected hospitals", "Heart failure",
                  "Readmission ratio by discharge volume", "Who is included in the comparison?"):
        assert label in business, label
    for absent in ("1 · State overview", "READM-30-HF-HRRP", "Hospitals in scope", "Share of results above 1.0", "Peer groups (M3)", " CCN "):
        assert absent not in business, absent
    assert not re.search(r"\((?:M|D|Q)\d+", business), "no method reference in the Business view of page 1"
    for label in ("1 · State overview", "2 · Hospital drill-down", "3 · Data quality and coverage", "Measure (condition): CMS measure id", "Hospitals in scope",
                  "Hospitals reporting this measure", "Share of results above 1.0", "Median ratio", "HF: READM-30-HF-HRRP",
                  "Ratio vs discharges: small volumes scatter more (M2)", "Peer groups (M3)", "CCN", "Rank basis", "(visual 7)"):
        assert label in technical, label
    assert "Readmissions overview" in invalid and "Hospitals in scope" not in invalid, "an invalid view reads as Business"
    # the numbers are the same in both views
    sentence = re.search(r"\d+ of \d+ reporting hospitals are above expected \(ratio above 1\.0\): [\d.]+%", business).group(0)
    assert sentence in technical, "the findings sentence reads the same in both views"


def test_business_words_replace_tokens_on_the_profile_and_quality_pages(chrome, demo):
    page = committed_page()
    profile_b = text_of(dom(page, f"#page=2&hospital={demo}", chrome=chrome))
    profile_t = text_of(dom(page, f"#page=2&hospital={demo}&view=technical", chrome=chrome))
    assert "Readmission ratios by condition" in profile_b and "Affiliation source" in profile_b and "Hospitals compared" in profile_b
    assert "Standard deviations from state mean" in profile_b and "Medicare payment adjustment" in profile_b
    assert "System mapping source" not in profile_b and "visual 18" not in profile_b and "ahrq_2023" not in profile_b
    assert "HRRP measures (" in profile_t and "System mapping source" in profile_t and "visual 18" in profile_t and "Payment adjustment (M6, M7)" in profile_t
    # the fixed summary sentences (T20) read the same in both views
    summary = re.search(r"Program FY \d{4} \([^)]+\): \d+ of \d+ HRRP measures reported[^.]*\.", profile_b).group(0)
    assert summary in profile_t
    quality_b = text_of(dom(page, "#page=3", chrome=chrome))
    quality_t = text_of(dom(page, "#page=3&view=technical", chrome=chrome))
    for label in ("Are all source records accounted for?", "Source rows", "Staged rows", "Rejected during validation", "Warehouse rows",
                  "Outside this program (critical access hospital)", "Absent from this dataset", "Where the health-system labels come from", "Affiliation unreviewed"):
        assert label in quality_b, label
    for absent in ("critical_access_exempt", "stg_reject", "Q12 identities", "Build details", "ahrq_2023"):
        assert absent not in quality_b, absent
    for label in ("Rows by layer: raw = stg + stg rejects, stg = dw + dw rejects (Q12)", "stg_reject", "critical_access_exempt", "Build details", "ahrq_2023"):
        assert label in quality_t, label


TECHNICAL_TOKEN = re.compile(r"\((?:[MDQ]\d{1,2}|visual \d+|§\d+|C\d)\b|\b[a-z]+_[a-z0-9_]+\b|\bCCN\b|\b(?:raw|stg|dw)\b")


def test_business_view_carries_no_technical_token_on_any_page(chrome, demo):
    """The scan the Phase B review asked for: method references, column and file names, layer names and CCN stay in the
    Technical view on every page, including a critical access hospital's profile and a hospital outside the ratio file."""
    coverage = read_csv("vw_coverage")
    exempt = sorted(r["hospital_id"] for r in coverage if r["dataset"] == "hrrp" and r["reason"] == "critical_access_exempt")[0]
    absent = sorted(r["hospital_id"] for r in coverage if r["dataset"] == "hrrp" and r["reason"] == "not_in_file")
    fragments = ["#page=1&measure=HF", "#page=1&measure=AMI", f"#page=2&hospital={demo}", f"#page=2&hospital={exempt}", "#page=3", "#page=3&dataset=mspb&trend=PN"]
    if absent:
        fragments.append(f"#page=2&hospital={absent[0]}")
    for fragment in fragments:
        text = text_of(dom(committed_page(), fragment, chrome=chrome))
        hits = sorted({m.group(0) for m in TECHNICAL_TOKEN.finditer(text)})
        assert not hits, f"{fragment}: {hits}"


def _hash_of(markup: str) -> dict:
    """The hash the page wrote after the actions ran (recorded by with_actions)."""
    from urllib.parse import parse_qs
    assert "data-action-error" not in markup, re.search(r'data-action-error="([^"]*)"', markup).group(1)
    m = re.search(r'data-hash="([^"]*)"', markup)
    assert m, "no hash recorded"
    return parse_qs(html.unescape(m.group(1)).lstrip("#"))


def test_view_buttons_and_reset_keep_the_hash_and_the_pressed_state_honest(chrome, tmp_path):
    """Clicks in a headless Chrome: Business drops the view key; Reset keeps the view and the page; a pasted hash without
    the key reads as Business even after Technical was chosen (Phase B review)."""
    page = with_actions(committed_page(), "document.getElementById('view-business').click()", tmp_path / "a")
    markup = dom(page, "#page=1&measure=AMI&view=technical", chrome=chrome)
    q = _hash_of(markup)
    assert "view" not in q and q.get("measure") == ["AMI"], q
    assert re.search(r'<button[^>]*id="view-business"[^>]*aria-pressed="true"', markup) and re.search(r'<button[^>]*id="view-technical"[^>]*aria-pressed="false"', markup)
    assert "Readmissions overview" in text_of(markup)
    page = with_actions(committed_page(), "document.getElementById('view-technical').click(); document.querySelector('.filters button.reset').click()", tmp_path / "b")
    markup = dom(page, "#page=1&measure=AMI", chrome=chrome)
    q = _hash_of(markup)
    assert q.get("view") == ["technical"] and "measure" not in q and "page" not in q, q
    assert re.search(r'<button[^>]*id="view-technical"[^>]*aria-pressed="true"', markup)
    assert "1 · State overview" in text_of(markup)
    page = with_actions(committed_page(), "document.getElementById('view-technical').click(); location.hash = '#page=1&measure=COPD'; window.dispatchEvent(new HashChangeEvent('hashchange'))", tmp_path / "c")
    markup = dom(page, "#page=1&measure=AMI", chrome=chrome)
    assert "view" not in _hash_of(markup) and "Readmissions overview" in text_of(markup) and "Chronic obstructive pulmonary disease (COPD)" in text_of(markup)


def test_single_system_caption_strips_its_reference_in_business(chrome, tmp_path):
    exports = exports_copy(tmp_path)
    def unreviewed(rows):
        for r in rows:
            r["health_system"] = "Unreviewed"
            r["system_mapping_source"] = "none"
        return rows
    patch_csv(exports, "vw_hospital", unreviewed)
    page = render_page(exports, tmp_path)
    business = text_of(dom(page, "#page=1&measure=HF", chrome=chrome))
    assert "Health-system review pending: no hospital is assigned to a system yet." in business and "(H2)" not in business
    technical = text_of(dom(page, "#page=1&measure=HF&view=technical", chrome=chrome))
    assert "Health-system review pending (H2): no hospital is assigned to a system yet." in technical

