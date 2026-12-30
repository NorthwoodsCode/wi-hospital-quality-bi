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
import os
import re
from urllib.parse import quote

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


# ---- Phase C: why these counts, the profile answers a question (D76) ----

def _current_fy(stem="vw_hrrp_scorecard"):
    return max(int(r["program_fy"]) for r in read_csv(stem))


def _system_with_most_critical_access():
    counts = {}
    for r in read_csv("vw_hospital"):
        if r["is_critical_access"] == "1" and r["health_system"] not in ("", "Unreviewed"):
            counts[r["health_system"]] = counts.get(r["health_system"], 0) + 1
    return max(sorted(counts), key=counts.get)


def _link_to(markup, hospital_id, name):
    """An anchor whose href carries this hospital and whose text is its name (the DOM dump escapes & as &amp;)."""
    return re.search(rf'<a href="[^"]*hospital={hospital_id}[^"]*"[^>]*>{re.escape(html.escape(name, quote=False))}(?: \({hospital_id}\))?</a>', markup)


def _bar_link(markup, hospital_id, name):
    """A bar label: an SVG anchor whose href carries this hospital and whose title names it (the text is truncated)."""
    return re.search(rf'<a href="[^"]*hospital={hospital_id}[^"]*"[^>]*><title>open the profile: {re.escape(html.escape(name, quote=False))}</title>', markup)


def _query(href):
    """The hash as a dict; a key at its default value is omitted by the page (hashOf), so the defaults are filled in."""
    from urllib.parse import parse_qs
    q = {"page": "1", "measure": "HF", "system": "", "type": "", "view": "", "theme": ""}
    q.update({k: v[0] for k, v in parse_qs(html.unescape(href).lstrip("#")).items()})
    return q


def _hrefs(markup, hospital_id):
    return [m for m in re.findall(r'<a href="(#page=2[^"]*)"', markup) if f"hospital={hospital_id}" in m]


def _overlap(a, b):
    """The page's rule: months between the later start and the day after the earlier end."""
    import datetime
    def span(label):
        s, e = label.split(" to ")
        return datetime.date.fromisoformat(s), datetime.date.fromisoformat(e)
    (sa, ea), (sb, eb) = span(a), span(b)
    start, end = max(sa, sb), min(ea, eb)
    if end < start:
        return "do not overlap"
    d2 = end + datetime.timedelta(days=1)
    months = (d2.year - start.year) * 12 + (d2.month - start.month)
    def length(s, e):
        d2 = e + datetime.timedelta(days=1)
        return (d2.year - s.year) * 12 + (d2.month - s.month)
    shorter = min(length(sa, ea), length(sb, eb))
    years = f" ({months // 12} year{'' if months // 12 == 1 else 's'})" if months % 12 == 0 else ""
    share = "share most of their discharges and are not independent readings" if months * 2 > shorter else "share some of their discharges"
    return f"overlap by {months} of {shorter} months{years}, so the two ratios {share}"


def test_why_these_counts_reconciles_and_links_every_excluded_site(chrome):
    system = _system_with_most_critical_access()
    hosp = [r for r in read_csv("vw_hospital") if r["health_system"] == system]
    ids = {r["hospital_id"] for r in hosp}
    fy = _current_fy()
    rows = [r for r in read_csv("vw_hrrp_scorecard") if r["hospital_id"] in ids and r["condition_code"] == "HF" and int(r["program_fy"]) == fy]
    rated = [r for r in rows if r["excess_readmission_ratio"] != ""]
    plotted = [r for r in rated if r["discharges"] != ""]
    with_row = {r["hospital_id"] for r in rows}
    exempt = [r for r in read_csv("vw_coverage") if r["hospital_id"] in ids and r["dataset"] == "hrrp" and r["reason"] == "critical_access_exempt" and r["hospital_id"] not in with_row]
    assert exempt, "the chosen system has a critical access hospital outside the ratio file"
    markup = dom(committed_page(), f"#page=1&measure=HF&system={quote(system)}", chrome=chrome)
    text = text_of(markup)
    assert f"{len(hosp)} selected, {len(rated)} with a published ratio, {len(plotted)} plotted" in text
    assert f"{len(hosp)} selected = {len(rated)} with a ratio + {len(hosp) - len(rated)} without; {len(rated)} with a ratio = {len(plotted)} plotted + {len(rated) - len(plotted)} without a discharge count" in text
    assert re.search(rf"Outside this program \(critical access hospital\): {len(exempt)}(?!\d)", text)
    names = {r["hospital_id"]: r["hospital_name"] for r in hosp}
    for r in exempt:
        assert _link_to(markup, r["hospital_id"], names[r["hospital_id"]]), names[r["hospital_id"]]
    for r in rated:   # the bar labels (SVG anchors) and the table names open the profile too
        assert _link_to(markup, r["hospital_id"], names[r["hospital_id"]]), names[r["hospital_id"]]
        assert _bar_link(markup, r["hospital_id"], names[r["hospital_id"]]), names[r["hospital_id"]]
    assert markup.count("<title>open the profile: ") == len(rated), "one bar anchor per published ratio"
    for r in exempt + rated:   # every profile link carries the selection
        for href in _hrefs(markup, r["hospital_id"]):
            q = _query(href)
            assert q["system"] == system and q["measure"] == "HF" and "whatif" not in q, href
    assert f"{len(rated)} published ratio{'' if len(rated) == 1 else 's'}, sorted by value" in text
    assert f"{len(plotted)} of {len(rated)} plotted" in text
    technical = text_of(dom(committed_page(), f"#page=1&measure=HF&system={quote(system)}&view=technical", chrome=chrome))
    assert f"{len(hosp)} selected, {len(rated)} with a published ratio, {len(plotted)} plotted" in technical
    assert f"critical_access_exempt: {len(exempt)}" in technical


def test_why_these_counts_explains_a_selection_with_no_reported_result(chrome):
    system = _system_with_most_critical_access()
    cah = [r for r in read_csv("vw_hospital") if r["health_system"] == system and r["is_critical_access"] == "1"]
    kind = max(sorted({r["hospital_type"] for r in cah}), key=lambda k: sum(1 for r in cah if r["hospital_type"] == k))
    chosen = [r for r in cah if r["hospital_type"] == kind]
    text = text_of(dom(committed_page(), f"#page=1&measure=HF&system={quote(system)}&type={quote(kind)}", chrome=chrome))
    assert "No reported results" in text
    assert f"{len(chosen)} selected, 0 with a published ratio, 0 plotted" in text
    assert f"0 published ratios for Heart failure, program FY {_current_fy()}; {len(chosen)} selected hospital{'' if len(chosen) == 1 else 's'} ha{'s' if len(chosen) == 1 else 've'} none:" in text
    assert re.search(rf"Outside this program \(critical access hospital\): {len(chosen)}(?!\d)", text)


def test_why_these_counts_names_every_unplotted_hospital_once_without_filters(chrome):
    fy = _current_fy()
    hosp = read_csv("vw_hospital")
    ids = {r["hospital_id"] for r in hosp}
    rows = [r for r in read_csv("vw_hrrp_scorecard") if r["condition_code"] == "HF" and int(r["program_fy"]) == fy and r["hospital_id"] in ids]
    by_id = {r["hospital_id"]: r for r in rows}
    cov = {r["hospital_id"]: r["reason"] for r in read_csv("vw_coverage") if r["dataset"] == "hrrp"}
    words = {"critical_access_exempt": "Outside this program (critical access hospital)", "not_in_file": "Absent from this dataset", "not_available": "not available"}
    groups = {}
    for h in hosp:
        row = by_id.get(h["hospital_id"])
        if row and row["excess_readmission_ratio"] != "":
            if row["discharges"] == "":
                key = f"Discharge count withheld ({words.get(row['discharges_reason'], row['discharges_reason']) or 'no reason given'})"
            else:
                continue
        elif row:
            key = f"Ratio not published ({words.get(row['not_reported_reason'], row['not_reported_reason']) or 'no reason given'})"
        else:
            key = words[cov[h["hospital_id"]]]
        groups.setdefault(key, set()).add(h["hospital_id"])
    assert len(groups) >= 3, groups.keys()
    markup = dom(committed_page(), "#page=1&measure=HF", chrome=chrome)
    text = text_of(markup)
    for key, members in groups.items():
        assert re.search(rf"{re.escape(key)}: {len(members)}(?!\d)", text), key
    why = re.search(r'<details class="why"[^>]*>.*?</details>', markup, re.S).group(0)
    linked = re.findall(r'hospital=([^&"]+)', why)
    assert len(linked) == len(set(linked)), "every hospital is named once in the breakdown"
    assert set(linked) == set().union(*groups.values()), "the breakdown names exactly the hospitals that are not plotted"
    assert re.search(r"Outside this program \(critical access hospital\): \d+(?!\d)", text) and ": 58 " not in key, "the counts come from the exports"


def test_rows_reported_without_a_ratio_are_counted_the_same_everywhere(chrome, tmp_path):
    fy = _current_fy()
    exports = exports_copy(tmp_path)
    blanked = []
    def unrate(rows):
        for row in rows:
            if row["condition_code"] == "HF" and int(row["program_fy"]) == fy and row["excess_readmission_ratio"] != "" and row["discharges"] != "" and len(blanked) < 2:
                row["excess_readmission_ratio"] = ""   # reported_flag stays 1: a reported row without a ratio (synthetic, unit test)
                blanked.append(row["hospital_id"])
        return rows
    patch_csv(exports, "vw_hrrp_scorecard", unrate)
    assert len(blanked) == 2
    rows = [r for r in read_csv("vw_hrrp_scorecard") if r["condition_code"] == "HF" and int(r["program_fy"]) == fy and r["reported_flag"] == "1" and r["excess_readmission_ratio"] != ""]
    rated = len(rows) - 2
    withheld = sum(1 for r in rows if r["discharges"] == "")
    text = text_of(dom(render_page(exports, tmp_path), "#page=1&measure=HF", chrome=chrome))
    assert f"Hospitals with a published ratio {rated} Heart failure, program FY {fy}; 2 reported without a ratio" in text
    assert f"{rated - withheld} of {rated} reported ratios have a published discharge count; {withheld} withheld" in text
    assert f"2 reported without a published ratio" in text
    assert re.search(rf"{rated} with a published ratio, {rated - withheld} plotted", text)
    assert f"Ratio not published (no reason given): 2" in text


def _trend_row():
    fy = _current_fy("vw_hrrp_trend")
    rows = sorted((r for r in read_csv("vw_hrrp_trend") if r["condition_code"] == "HF" and int(r["program_fy"]) == fy and r["prior_ratio"] and r["excess_readmission_ratio"]
                   and r["prior_state_median"] and r["state_median"] and r["method_break_flag"] != "1" and r["ratio_change"] not in ("", "0", "0.0000")), key=lambda r: r["hospital_id"])
    assert rows, "a hospital with both years reported and no method break"
    return rows[0]


def test_change_card_states_both_windows_and_the_signed_change(chrome):
    r = _trend_row()
    text = text_of(dom(committed_page(), f"#page=2&hospital={r['hospital_id']}&measure=HF", chrome=chrome))
    assert "How has this hospital changed, Heart failure?" in text
    assert f"{float(r['ratio_change']):+.4f} ratio units, from {float(r['prior_ratio']):.4f} to {float(r['excess_readmission_ratio']):.4f}" in text
    assert f"the state median moved from {float(r['prior_state_median']):.4f} to {float(r['state_median']):.4f}" in text
    assert r["prior_period_label"] in text and r["period_label"] in text
    assert f"The two measurement windows {_overlap(r['prior_period_label'], r['period_label'])}." in text
    assert "Change not stated" not in text


def test_change_card_states_a_short_or_absent_overlap_without_claiming_independence(chrome, tmp_path):
    r = _trend_row()
    key = (r["hospital_id"], r["condition_code"], r["program_fy"])
    cur_start, cur_end = r["period_label"].split(" to ")
    import datetime
    s = datetime.date.fromisoformat(cur_start)
    one_month = f"{(s - datetime.timedelta(days=1)).replace(day=1).replace(year=s.year - 3).isoformat()} to {(s + datetime.timedelta(days=31)).replace(day=1) - datetime.timedelta(days=1)}"
    none = f"{(s.replace(year=s.year - 4)).isoformat()} to {(s - datetime.timedelta(days=1)).isoformat()}"
    for label, expect in ((one_month, "share some of their discharges"), (none, "The two measurement windows do not overlap.")):
        folder = tmp_path / label[:4]
        exports = exports_copy(folder)
        def relabel(rows, label=label):
            for row in rows:
                if (row["hospital_id"], row["condition_code"], row["program_fy"]) == key:
                    row["prior_period_label"] = label
            return rows
        patch_csv(exports, "vw_hrrp_trend", relabel)
        text = text_of(dom(render_page(exports, folder), f"#page=2&hospital={r['hospital_id']}&measure=HF", chrome=chrome))
        assert expect in text, (label, expect)
        if expect != "The two measurement windows do not overlap.":
            assert f"The two measurement windows {_overlap(label, r['period_label'])}." in text
            assert "overlap by 1 of" in text and "1 months" not in text.replace(" of ", " ")
        assert "share most" not in text


def test_change_card_suppresses_the_change_on_a_method_break_or_a_missing_year(chrome, tmp_path):
    r = _trend_row()
    key = (r["hospital_id"], r["condition_code"], r["program_fy"])
    exports = exports_copy(tmp_path)
    def broken(rows):
        for row in rows:
            if (row["hospital_id"], row["condition_code"], row["program_fy"]) == key:
                row["method_break_flag"] = "1"
                row["break_note"] = "synthetic method break (unit test)"
        return rows
    patch_csv(exports, "vw_hrrp_trend", broken)
    text = text_of(dom(render_page(exports, tmp_path), f"#page=2&hospital={r['hospital_id']}&measure=HF", chrome=chrome))
    assert re.search(r"Change not stated\s*:\s*synthetic method break \(unit test\)", text), "the break note is the reason"
    assert f"{float(r['prior_ratio']):.4f}" in text and f"{float(r['excess_readmission_ratio']):.4f}" in text, "both years' values stay visible"
    assert "ratio units" not in text
    exports2 = exports_copy(tmp_path / "second")
    def missing(rows):
        for row in rows:
            if (row["hospital_id"], row["condition_code"], row["program_fy"]) == key:
                row["prior_ratio"] = ""
                row["prior_discharges"] = ""
                row["ratio_change"] = ""
                row["change_status"] = "prior_year_not_reported"
        return rows
    patch_csv(exports2, "vw_hrrp_trend", missing)
    text = text_of(dom(render_page(exports2, tmp_path / "second"), f"#page=2&hospital={r['hospital_id']}&measure=HF", chrome=chrome))
    assert re.search(r"Change not stated\s*:\s*no prior-year ratio \(no reason given\)", text), "the prior year's own scorecard row gives the reason, not the status"
    assert "no ratio that year" in text and "withheld withheld" not in text, "a blank discharge count in a year without a ratio is not called withheld"


def test_star_tile_counts_the_hospitals_sharing_the_rating(chrome):
    stars = [r for r in read_csv("vw_hcahps") if r["measure_id"] == "H_STAR_RATING"]
    mine = sorted((r for r in stars if r["value"] != ""), key=lambda r: r["hospital_id"])[0]
    peers = {r["hospital_id"] for r in stars if r["period_label"] == mine["period_label"] and r["value"] != ""}
    share = {r["hospital_id"] for r in stars if r["period_label"] == mine["period_label"] and r["value"] == mine["value"]}
    business = text_of(dom(committed_page(), f"#page=2&hospital={mine['hospital_id']}", chrome=chrome))
    assert f"{int(float(mine['value']))} of 5 stars" in business
    assert f"{len(share)} of {len(peers)} reporting hospitals share this rating" in business
    assert "state rank" not in business.split("Patient experience star rating")[1].split("share this rating")[1][:200].lower()
    technical = text_of(dom(committed_page(), f"#page=2&hospital={mine['hospital_id']}&view=technical", chrome=chrome))
    assert f"state rank {int(float(mine['state_rank']))} of {int(float(mine['state_peer_n']))}" in technical
    assert "Overall hospital rating (CMS, all measures)" in business, "the overall rating stays apart from patient experience"


def test_exempt_hospital_leads_with_the_coverage_explanation(chrome):
    cah = sorted(r["hospital_id"] for r in read_csv("vw_coverage") if r["dataset"] == "hrrp" and r["reason"] == "critical_access_exempt")[0]
    text = text_of(dom(committed_page(), f"#page=2&hospital={cah}&measure=HF", chrome=chrome))
    lead = text.index("Outside the readmissions program")
    assert lead < text.index("Readmission ratios by condition") and lead < text.index("Hospital summary")
    assert "not a zero and not a rank" in text
    assert "Outside this program (critical access hospital)" in text, "the blank cells carry the coverage reason"
    assert "No year-over-year row for this hospital and Heart failure: Outside this program (critical access hospital)." in text


def test_back_to_overview_and_profile_links_carry_the_filters(chrome, demo):
    me = next(r for r in read_csv("vw_hospital") if r["hospital_id"] == demo)
    kind, system = me["hospital_type"], me["health_system"]
    markup = dom(committed_page(), f"#page=2&hospital={demo}&measure=COPD&type={quote(kind)}&system={quote(system)}&view=technical&theme=dark", chrome=chrome)
    back = _query(re.search(r'<a class="back" href="([^"]*)"', markup).group(1))
    assert back == {"page": "1", "measure": "COPD", "system": system, "type": kind, "hospital": demo, "view": "technical", "theme": "dark"}, back   # the hospital stays, so the profile tab returns to it
    overview = dom(committed_page(), f"#page=1&measure=COPD&type={quote(kind)}&system={quote(system)}&view=technical&theme=dark", chrome=chrome)
    hrefs = [_query(m) for m in re.findall(r'<a href="(#page=2[^"]*)"', overview)]
    assert hrefs and all(q["measure"] == "COPD" and "hospital" in q and q["system"] == system and q["type"] == kind and q["view"] == "technical" and q["theme"] == "dark" and "whatif" not in q for q in hrefs), "every profile link carries the selection, the view and the theme, never the what-if"
    assert "Choose a hospital above, or open one from a name on the overview page" in text_of(dom(committed_page(), "#page=2", chrome=chrome))


def test_profile_sections_are_expandable_and_a_duplicate_key_fails_the_check(chrome, demo, tmp_path):
    markup = dom(committed_page(), f"#page=2&hospital={demo}", chrome=chrome)
    for sid in ("sec-unplanned", "sec-payment", "sec-experience"):
        assert re.search(rf'<details class="section" id="{sid}"(?! open)', markup), sid
    text = text_of(markup)
    assert "Patient experience and spending" in text and "Medicare payment adjustment" in text and "Hospital summary" in text
    assert text.index("Hospital summary") < text.index("Unplanned visits, as published by CMS")
    fy = _current_fy()
    exports = exports_copy(tmp_path)
    def duplicate(rows):
        extra = next(r for r in rows if r["condition_code"] == "HF" and int(r["program_fy"]) == fy and r["excess_readmission_ratio"] != "")
        return rows + [dict(extra)]
    patch_csv(exports, "vw_hrrp_scorecard", duplicate)
    page = render_page(exports, tmp_path)
    quality = text_of(dom(page, "#page=3&view=technical", chrome=chrome))
    assert re.search(r"does not hold\s+One vw_hrrp_scorecard row per \(hospital_id, condition_code\)", quality)
    overview = text_of(dom(page, "#page=1&measure=HF", chrome=chrome))
    assert "1 duplicate hospital-and-condition key in the ratio rows for this selection" in overview
    assert "with a ratio +" not in overview, "the equation is not printed while a count needs review"
    committed = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    assert re.search(r"holds\s+One ratio row per hospital and condition", committed)
    assert re.search(r"holds\s+One row per hospital in the hospital file", committed)
    exports2 = exports_copy(tmp_path / "hosp")
    patch_csv(exports2, "vw_hospital", lambda rows: rows + [dict(rows[0])])
    page2 = render_page(exports2, tmp_path / "hosp")
    assert re.search(r"does not hold\s+One row per hospital in the hospital file", text_of(dom(page2, "#page=3", chrome=chrome)))
    overview2 = text_of(dom(page2, "#page=1&measure=HF", chrome=chrome))
    assert "1 hospital id appears more than once in the hospital file for this selection" in overview2 and "with a ratio +" not in overview2


# ---- Phase D: the data-quality page as a support workflow (D77) ----

def _states():
    return read_csv("vw_scope_settings")[0]["states"]


def test_quality_page_opens_with_the_selected_hospital_and_labels_every_scope(chrome):
    cah = sorted(r["hospital_id"] for r in read_csv("vw_coverage") if r["dataset"] == "hrrp" and r["reason"] == "critical_access_exempt")[0]
    name = next(r["hospital_name"] for r in read_csv("vw_hospital") if r["hospital_id"] == cah)
    markup = dom(committed_page(), f"#page=3&hospital={cah}", chrome=chrome)
    text = text_of(markup)
    first = text.index(f"Is this hospital in each file? {name}")
    assert first < text.index("Coverage by hospital type") < text.index("Source ids with no hospital row") < text.index("Sources with all rows accounted for")
    words = {"reported": "Reported", "critical_access_exempt": "Outside this program (critical access hospital)", "not_in_file": "Absent from this dataset", "present_all_suppressed": "All results withheld"}
    files = {"hrrp": "Readmissions (HRRP)", "mspb": "Medicare spending per beneficiary"}
    mine = {r["dataset"]: r["reason"] for r in read_csv("vw_coverage") if r["hospital_id"] == cah}
    assert mine["hrrp"] == "critical_access_exempt"
    for ds in ("hrrp", "mspb"):
        assert f"{files[ds]} {words[mine[ds]]}" in text, (ds, mine[ds])
    back = html.unescape(re.search(r'<a class="back" href="([^"]*)"', markup).group(1))
    assert "page=2" in back and f"hospital={cah}" in back
    for chip in ("Selected hospital", f"Statewide ({_states()})", "Full source files (every state)"):
        assert chip in text, chip
    assert "Why is a hospital missing, and did any records disappear during processing?" in text
    assert "The overview's system and type filters do not apply here" in text
    plain = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    assert "Is this hospital in each file?" not in plain and "Back to this hospital" not in plain


def test_reconcile_summary_counts_and_show_calculation(chrome):
    counts = {}
    for r in read_csv("vw_data_quality"):
        counts.setdefault(r["source"], {})[r["layer"]] = (int(r["rows"]) if r["rows"] != "" else None, r["source_modified"])
    status = {}
    for src, c in counts.items():
        if any(c.get(l, (None,))[0] is None for l in ("raw", "stg", "stg_reject", "dw", "dw_reject")):
            status[src] = "unavailable"; continue
        raw, stg, sr, dw, dr = (c[l][0] for l in ("raw", "stg", "stg_reject", "dw", "dw_reject"))
        status[src] = "broken" if raw != stg + sr or stg != dw + dr else "rejects" if sr + dr else "ok"
    n = lambda s: sum(1 for v in status.values() if v == s)
    markup = dom(committed_page(), "#page=3", chrome=chrome)
    text = text_of(markup)
    assert f"Sources with all rows accounted for {n('ok')} of {len(status)} sources" in text
    assert re.search(rf"Sources with rejected rows to review {n('rejects')}(?!\d)", text)
    assert re.search(rf"Sources whose counts do not reconcile {n('broken')}(?!\d)", text) and re.search(rf"Sources with a check unavailable {n('unavailable')}(?!\d)", text)
    assert "1 rows rejected" not in text
    src = next(s for s, v in status.items() if v == "rejects")
    c = counts[src]
    raw, stg, sr, dw, dr = (c[l][0] for l in ("raw", "stg", "stg_reject", "dw", "dw_reject"))
    assert f"Source rows {raw:,} = staged rows {stg:,} + validation rejects {sr:,} (difference 0)" in text
    assert f"Staged rows {stg:,} = warehouse rows {dw:,} + warehouse rejects {dr:,} (difference 0)" in text
    assert f"CMS refresh date {c['raw'][1]}" in text
    assert markup.count("<summary>Show calculation</summary>") == len(status) - n("unavailable"), "one control per source whose counts are all present"


def test_a_difference_sorts_first_and_counts_as_not_reconciled(chrome, tmp_path):
    exports = exports_copy(tmp_path)
    sources = sorted({r["source"] for r in read_csv("vw_data_quality")})
    broken, gone = sources[-1], sources[0]
    def patch(rows):
        out = []
        for r in rows:
            if r["source"] == gone and r["layer"] == "dw_reject":
                continue
            if r["source"] == broken and r["layer"] == "dw":
                r["rows"] = str(int(r["rows"]) - 5)
            out.append(r)
        return out
    patch_csv(exports, "vw_data_quality", patch)
    text = text_of(dom(render_page(exports, tmp_path), "#page=3", chrome=chrome))
    assert re.search(r"Sources whose counts do not reconcile 1(?!\d)", text) and re.search(r"Sources with a check unavailable 1(?!\d)", text)
    assert text.index("Counts do not reconcile") < text.index("Check unavailable") < text.index("All rows accounted for"), "differences sort first"
    assert "Differences: 0 and +5" in text


def test_unmatched_ids_are_listed_under_the_documented_rule(chrome):
    ids = sorted({r["hospital_id"] for r in read_csv("vw_coverage") if r["reason"] == "not_in_hospital_file"})
    business = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    technical = text_of(dom(committed_page(), "#page=3&view=technical", chrome=chrome))
    assert "Source ids with no hospital row" in business
    card = business.split("Source ids with no hospital row")[1].split("Sources with all rows accounted for")[0]
    for i in ids:
        assert re.search(rf"{i}(?!\d)", card), i
    assert "An unmatched id that no file in scope places in this state is not listed here" in card
    if ids:
        files = sorted({r["dataset"] for r in read_csv("vw_coverage") if r["hospital_id"] == ids[0] and r["reason"] == "not_in_hospital_file"})
        asked = text_of(dom(committed_page(), f"#page=3&hospital={ids[0]}", chrome=chrome))
        assert f"Hospital id {ids[0]}: no row in the hospital file" in asked, "the id the address asked for is explained, not dropped"
        assert "it is listed below under the source ids with no hospital row" in asked
        assert "Is this hospital in each file?" not in asked
    unknown = text_of(dom(committed_page(), "#page=3&hospital=000000", chrome=chrome))
    assert "Hospital id 000000: no row in the hospital file" in unknown and "No file in scope carries this id" in unknown
    if not ids:
        assert "Every source id in scope has a row in the hospital file." in business
    assert "kept in the reject table" in business and "No closure or merger is inferred" in business
    assert "hospital_not_in_dim" in technical and "D30" in technical and "D50" in technical


def test_how_was_this_checked_names_its_sources_in_technical_only(chrome):
    business = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    technical = text_of(dom(committed_page(), "#page=3&view=technical", chrome=chrome))
    assert "How was this checked?" in business and "computed in the browser from the exported files embedded in it" in business
    assert "The warehouse tests run against the database and are separate" in business
    for ref in ("vw_coverage.csv (Q07 is the HRRP-only query of the same idea)", "vw_data_quality.csv, Q12", "vw_hrrp_trend.csv, Q15", "vw_penalty.csv, vw_penalty_measure.csv, Q16"):
        assert ref in technical, ref
        assert ref not in business


def test_affiliation_hint_counts_the_mapping_sources_beside_the_system_filter(chrome, demo):
    counts = {}
    for r in read_csv("vw_hospital"):
        counts[r["system_mapping_source"] or "none"] = counts.get(r["system_mapping_source"] or "none", 0) + 1
    words = {"ahrq_2023": "AHRQ 2023 affiliation", "none": "Affiliation unreviewed", "owner_review": "Confirmed by review", "name_heuristic": "Guessed from the name, for review"}
    overview = text_of(dom(committed_page(), "#page=1", chrome=chrome))
    profile = text_of(dom(committed_page(), f"#page=2&hospital={demo}", chrome=chrome))
    for page in (overview, profile):
        assert f"Health-system labels for {sum(counts.values())} hospitals:" in page
        for k, v in counts.items():
            assert re.search(rf"{re.escape(words.get(k, k))} {v}(?!\d)", page), (k, v)
        assert "may differ from current ownership" in page and "(H2)" not in page and "worksheet is the owner's step" not in page
    assert "the review worksheet is the owner's step (H2)" in text_of(dom(committed_page(), "#page=1&view=technical", chrome=chrome))


def test_coverage_note_follows_the_dataset_and_the_page_keeps_its_open_panels(chrome, tmp_path):
    def note(dataset):   # the coverage card's note only
        text = text_of(dom(committed_page(), f"#page=3&dataset={dataset}", chrome=chrome))
        return text.split("Coverage by hospital type")[1].split("Source ids with no hospital row")[0]
    hrrp, mspb, other = note("hrrp"), note("mspb"), note("unplanned")
    assert "so their absence from this file is expected" in hrrp and "every score withheld" not in hrrp
    assert "The spending file carries critical access hospitals with every score withheld" in mspb and "absence from this file is expected" not in mspb
    assert "critical access hospitals appear in it as published" in other and "absence" not in other
    # the Why these counts? summary keeps its marker styling (the selectors are written in full) and the panels keep their state across a re-render
    markup = dom(committed_page(), "#page=1", chrome=chrome)
    css = re.search(r"<style>(.*?)</style>", markup, re.S).group(1)
    for sel in ("details.why summary,details.how summary,details.section summary{", "details.why summary::before,", "details.why[open] summary::before,"):
        assert sel in css, sel
    assert "details.why,details.how summary" not in css
    script = """
      document.getElementById('how').open = true; document.getElementById('how').dispatchEvent(new Event('toggle'));
      var c = document.querySelector('details.calc'); c.open = true; c.dispatchEvent(new Event('toggle'));
      location.hash = '#page=3&dataset=mspb'; window.dispatchEvent(new HashChangeEvent('hashchange'));
      document.body.dataset.howOpen = String(document.getElementById('how').open);
      document.body.dataset.calcOpen = String(document.querySelector('details.calc').open);
    """
    after = dom(with_actions(committed_page(), script, tmp_path), "#page=3", chrome=chrome)
    assert 'data-how-open="true"' in after and 'data-calc-open="true"' in after, "open panels survive the re-render"


# ---- Phase E: tablet usability (D78) ----

def _run_script(script, fragment, tmp_path, chrome, width=1280, height=900):
    markup = dom(with_actions(committed_page(), script, tmp_path), fragment, width=width, height=height, chrome=chrome)
    assert "data-action-error" not in markup, render_error(markup)
    return markup


def _data(markup, name):
    m = re.search(rf'data-{name}="([^"]*)"', markup)
    return html.unescape(m.group(1)) if m else None


# The charts are drawn in an animation frame after the page renders; an action script that needs a chart mark waits
# for that frame (it may or may not have run before the appended script executes), and reports its own errors.
WHEN_DRAWN = """
      var whenDrawn = function(fn) { if (document.querySelector('.chart svg')) { try { fn(); } catch (e) { document.body.dataset.actionError = String(e && e.stack || e); } } else setTimeout(function() { whenDrawn(fn); }, 10); };
"""


def test_a_tap_pins_the_tooltip_with_a_close_action_and_escape_returns_focus(chrome, tmp_path):
    script = WHEN_DRAWN + """whenDrawn(function() {
      var mark = document.querySelector('svg rect.mark'); mark.dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: 300, clientY: 400}));
      var tip = document.getElementById('tip');
      document.body.dataset.pinned = String(!tip.hidden && tip.classList.contains('pinned') && !!tip.querySelector('.tipclose'));
      document.body.dataset.tipText = tip.textContent;
      mark.dispatchEvent(new PointerEvent('pointerleave', {bubbles: true}));
      document.body.dataset.stays = String(!tip.hidden);
      document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
      document.body.dataset.afterEsc = String(tip.hidden) + '/' + String(document.activeElement === mark);
      mark.dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: 300, clientY: 400}));
      tip.querySelector('.tipclose').click();
      document.body.dataset.afterClose = String(tip.hidden) + '/' + String(document.activeElement === mark);
      mark.scrollIntoView({block: 'center'}); mark.focus(); mark.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
      document.body.dataset.byKey = String(!tip.hidden && tip.classList.contains('pinned')) + '/' + String(document.activeElement === tip.querySelector('.tipclose'));
      var bottom = tip.getBoundingClientRect().bottom; document.body.dataset.inView = String(bottom <= window.innerHeight);
    });"""
    markup = _run_script(script, "#page=1", tmp_path, chrome)
    assert _data(markup, "pinned") == "true", "a click pins the tooltip and shows Close"
    assert "Close" in _data(markup, "tip-text") and len(_data(markup, "tip-text")) > 10
    assert _data(markup, "stays") == "true", "leaving the mark does not hide a pinned tooltip"
    assert _data(markup, "after-esc") == "true/true", "Escape hides it and returns focus to the mark"
    assert _data(markup, "after-close") == "true/true", "Close hides it and returns focus to the mark"
    assert _data(markup, "by-key") == "true/true", "Enter on a focused mark pins it and moves focus to Close"
    assert _data(markup, "in-view") == "true", "a pinned tip is measured with its Close button, so it stays inside the viewport"
    slope = WHEN_DRAWN + """whenDrawn(function() {
      var hit = document.querySelector('svg line.mark'); hit.focus();
      document.body.dataset.slopeFocus = String(document.activeElement === hit);
      hit.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
      document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
      document.body.dataset.slopeBack = String(document.activeElement === hit) + '/' + String(document.getElementById('tip').hidden);
    });"""
    markup = _run_script(slope, "#page=3&open=all", tmp_path / "slope", chrome)
    assert _data(markup, "slope-focus") == "true", "a slope line hit holds keyboard focus (it is not re-appended on focus)"
    assert _data(markup, "slope-back") == "true/true", "Escape releases the pinned slope tip and returns focus"
    css = re.search(r"<style>(.*?)</style>", markup, re.S).group(1)
    assert "button:focus-visible,select:focus-visible,input:focus-visible,a:focus-visible,summary:focus-visible{outline:2px solid var(--focus)" in css
    assert "@media (pointer:coarse){" in css and "min-height:44px" in css


def test_focus_and_open_panels_survive_a_theme_change_and_a_tab_change(chrome, tmp_path, demo):
    script = """
      var sel = document.querySelector('select[data-key="measure"]'); sel.focus(); document.getElementById('theme').click();
      document.body.dataset.afterTheme = String(document.activeElement && document.activeElement.dataset.key) + '/' + document.documentElement.dataset.theme;
      var tab = document.querySelectorAll('#tabs button')[1]; tab.focus(); tab.click();
      document.body.dataset.afterTab = String(document.activeElement && document.activeElement.getAttribute('aria-selected')) + '/' + document.activeElement.textContent;
      var why = document.getElementById('why'); document.body.dataset.whyOpen = String(why === null);
    """
    markup = _run_script(script, "#page=1", tmp_path, chrome)
    assert _data(markup, "after-theme") == "measure/dark", "the condition select keeps focus through the theme re-render"
    assert _data(markup, "after-tab") == "true/Hospital profile", "the clicked tab keeps focus after the tabs are rebuilt"
    script2 = """
      var d = document.getElementById('sec-payment'); var c = d.querySelector('.chart');
      c.dataset.width = '900';   // simulated: Chrome lays out a closed panel, so the fallback width (a browser that does not) is set by hand
      d.open = true; d.dispatchEvent(new Event('toggle'));
      setTimeout(function() {
        var c2 = d.querySelector('.chart'); document.body.dataset.chart = c2.dataset.width + '/' + c2.clientWidth;
        document.getElementById('theme').click();
        document.body.dataset.stillOpen = String(document.getElementById('sec-payment').open);
      }, 50);
    """
    markup = _run_script(script2, f"#page=2&hospital={demo}", tmp_path / "two", chrome)
    after, width = _data(markup, "chart").split("/")
    assert after == width and int(width) > 0 and width != "900", "the chart is redrawn at its real width once the panel opens"
    assert _data(markup, "still-open") == "true", "an opened panel stays open across the theme re-render"
    script3 = WHEN_DRAWN + """whenDrawn(function() {
      var tv = document.getElementById('tv-ratios'); tv.open = true; tv.dispatchEvent(new Event('toggle'));
      var mark = document.querySelector('svg rect.mark'); mark.dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: 300, clientY: 400}));
      window.dispatchEvent(new Event('resize'));
      setTimeout(function() {
        document.body.dataset.afterResize = String(!document.getElementById('tip').hidden) + '/' + String(document.getElementById('tv-ratios').open);
        document.getElementById('theme').click();
        document.body.dataset.tvOpen = String(document.getElementById('tv-ratios').open);
      }, 300);
    });"""
    markup = _run_script(script3, "#page=1", tmp_path / "three", chrome)
    assert _data(markup, "after-resize") == "true/true", "a height-only resize re-renders nothing: the pinned tip and the open table view stay"
    assert _data(markup, "tv-open") == "true", "an opened table view stays open across the theme re-render"
    calc = """
      var d = document.querySelector('details.calc'); var sm = d.querySelector('summary'); sm.focus(); d.open = true; d.dispatchEvent(new Event('toggle'));
      document.getElementById('theme').click();
      var again = document.getElementById(d.id); document.body.dataset.calc = String(again && again.open) + '/' + String(document.activeElement === (again && again.querySelector('summary')));
    """
    markup = _run_script(calc, "#page=3", tmp_path / "calc", chrome)
    assert _data(markup, "calc") == "true/true", "an opened calculation keeps its state and its summary keeps focus across a re-render"


def test_pages_fit_the_tablet_viewports(chrome, tmp_path, demo):
    script = """
      var first = [...document.querySelectorAll('.card h3')].find(function(x) { return x.closest('.card').querySelector('.chart'); });
      document.body.dataset.chartTop = String(Math.round(first.getBoundingClientRect().top));
      document.body.dataset.width = document.documentElement.scrollWidth + '/' + document.documentElement.clientWidth;
      var findings = document.querySelector('.findings'); document.body.dataset.findingsTop = findings ? String(Math.round(findings.getBoundingClientRect().top)) : 'none';
    """
    for width, height in ((1280, 800), (1024, 768)):   # landscape: the selected context, the findings and the first chart heading fit the opening screen
        markup = _run_script(script, "#page=1", tmp_path / f"{width}", chrome, width, height)
        sw, cw = map(int, _data(markup, "width").split("/"))
        assert sw <= cw and cw >= width - 20, "the document stays inside the viewport (the client width excludes a scrollbar)"
        assert int(_data(markup, "findings-top")) < height and int(_data(markup, "chart-top")) < height, (width, height, _data(markup, "chart-top"))
    for fragment in ("#page=1", f"#page=2&hospital={demo}", "#page=3"):   # portrait: no horizontal scroll on any page
        markup = _run_script("document.body.dataset.width = document.documentElement.scrollWidth + '/' + document.documentElement.clientWidth;", fragment, tmp_path / "portrait", chrome, 800, 1280)
        sw, cw = map(int, _data(markup, "width").split("/"))
        assert sw <= cw and cw >= 780, fragment
    css = re.search(r"<style>(.*?)</style>", dom(committed_page(), "#page=1", chrome=chrome), re.S).group(1)
    assert ".card.tile{grid-column:span 6 !important}" in css, "two tiles per row below 1000 px"
    assert "@media (max-height:820px) and (min-width:1000px)" in css
    coarse = css.split("@media (pointer:coarse){")[1].split("}}")[0]
    assert "summary{min-height:44px;padding:6px 0;box-sizing:border-box}" in coarse and "summary{min-height:44px;display:flex" not in coarse, "the touch rule keeps the disclosure marker of About and Table view"
    narrow = text_of(dom(committed_page(), f"#page=2&hospital={demo}&open=all", width=1024, height=768, chrome=chrome))
    assert "Wider than the screen: the table scrolls sideways" in narrow, "a table wider than its card says so at 1024 px"
    assert "Wider than the screen" not in text_of(dom(committed_page(), "#page=1", width=1440, height=900, chrome=chrome)), "the all-conditions table fits its card once its headings wrap"


def test_screenshot_viewports_hold_the_whole_page(chrome):
    if os.environ.get("CI"):
        pytest.skip("page height follows the machine's fonts: make screenshots refuses a short viewport where the PNGs are rendered")
    from hqbi.preview import _page_height, build_payload, screenshot_targets
    url = committed_page().resolve().as_uri()
    for name, fragment, width, height in screenshot_targets(build_payload()):
        recorded = _page_height(chrome, url + fragment, width, height)   # the flags `make screenshots` renders with (no scrollbar)
        assert recorded <= height, f"{name}: the page is {recorded} px tall at its viewport of {height}; re-measure VIEWPORTS"
        assert recorded > height - 160, f"{name}: a viewport far taller than the page leaves a blank band ({recorded} of {height})"


def test_long_tables_say_they_scroll_and_open_all_opens_every_panel(chrome, demo):
    text = text_of(dom(committed_page(), "#page=3", chrome=chrome))
    rows = sum(1 for r in read_csv("vw_hrrp_trend") if int(r["program_fy"]) == _current_fy("vw_hrrp_trend"))   # the year-over-year table lists every condition
    assert rows > 12 and "Longer than its box: the table scrolls inside it" in text, "a table taller than its box says so"
    assert "rows: the table scrolls" not in text, "no second row count beside a Table view summary"
    markup = dom(committed_page(), f"#page=2&hospital={demo}&open=all", chrome=chrome)
    for sid in ("sec-unplanned", "sec-payment", "sec-experience"):
        assert re.search(rf'<details class="section" id="{sid}" open', markup), sid
    assert "open=all" not in html.unescape(re.search(r'<a class="back" href="([^"]*)"', markup).group(1)), "open=all is not a state key and never reaches a link"

