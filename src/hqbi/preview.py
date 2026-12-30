"""Rendered dashboard preview: one static HTML page built from the committed exports.

`hqbi preview` reads ``exports/vw_*.csv``, keeps the columns the build sheet's visuals use, and writes
``bi/preview/index.html``: the template ``preview_template.html`` with the data embedded as JSON. The page lays
out the three pages of ``bi/DASHBOARD_BUILD_SHEET.md`` in HTML and SVG and computes every card, rank colour and
footer in the browser from that data, so nothing in it is typed. It is a preview of the sheet, not the
dashboard the owner builds by hand in the BI tool (BUILD_SPEC H3); DEVIATIONS D67 records the decision.

The output is deterministic: no timestamps are written (the load time shown on page 3 is the ``loaded_at``
value the export carries), JSON keys are sorted and the data is written compactly, so the committed file
changes only when the exports do. ``hqbi screenshots`` renders the three pages with a headless Chrome into
``bi/screenshots/`` for the README.
"""

from __future__ import annotations

import csv
import json
import shutil
import os
import re
import subprocess
from pathlib import Path

from hqbi.config import EXPORTS_DIR, REPO_ROOT

PREVIEW_DIR = REPO_ROOT / "bi" / "preview"
PREVIEW_PATH = PREVIEW_DIR / "index.html"
SCREENSHOTS_DIR = REPO_ROOT / "bi" / "screenshots"
MEDIA_DIR = REPO_ROOT / "docs" / "media"
MEDIA = (("social-preview", 1280, 640), ("architecture", 1920, 1080))   # docs/media/<name>.html -> <name>.png at this size
TEMPLATE_PATH = Path(__file__).with_name("preview_template.html")
DATA_TOKEN = "__HQBI_DATA_JSON__"

# Columns typed as numbers in the page (the build sheet's Power Query type list, §1 step 2). Everything else
# stays text, so a CCN keeps its leading zeros. A blank is null whatever the type.
DECIMAL_COLUMNS = frozenset(
    """excess_readmission_ratio predicted_rate expected_rate state_z state_peer_mean state_peer_median
    state_lower_fence state_upper_fence national_percentile national_median weighted_ratio simple_mean_ratio
    score lower_estimate higher_estimate payment_adjustment_factor penalty_pct penalty_pct_published
    dual_proportion neutrality_modifier state_median_penalty_pct national_median_penalty_pct supplemental_err
    cms_peer_group_median_err excess_vs_peer_median drg_payment_ratio pdc_excess_readmission_ratio value
    response_rate_pct state_median prior_ratio ratio_change prior_state_median prior_national_median
    penalty_contribution_pct contribution_share_pct penalty_uncapped_pct penalty_recomputed_pct
    recompute_residual_pct top_contribution_share_pct lowest_ratio highest_ratio outlier_fence_multiplier
    penalty_recompute_tolerance_pct""".split()
)
INTEGER_COLUMNS = frozenset(
    """discharges readmissions state_rank state_peer_n national_quartile national_peer_n program_fy rows
    layer_order measures_present measures_reported denominator patients patients_returned cms_peer_group
    measures_eligible measures_with_penalty_indicator eligible_discharges completed_surveys prior_fy
    prior_discharges years_between hospitals_with_rows hospitals_reporting hospitals_in_weighted_mean
    count_above_1 discharges_in_weighted_mean overall_rating reported_flag excess_flag low_volume_flag
    is_critical_access has_emergency_services has_hrrp_rows has_unplanned_rows has_penalty_rows has_hcahps_rows
    has_mspb_rows state_tukey_outlier ratio_file_fy_matches reduction_flag at_cap_flag penalty_indicator
    pdc_ratio_file_loaded pdc_ratio_matches prior_excess_flag method_break_flag score_above_one_flag
    present_flag contribution_rank conditions_contributing recompute_matches cap_binds_flag measures_with_rows
    measures_above_one measures_at_or_below_one measures_low_volume measures_unknown_volume
    measures_state_tukey_outlier low_volume_threshold min_peers_for_z method_break_after_fy current_hrrp_fy""".split()
)

# Table in the page -> (export file stem, columns kept, row filter). Columns are the ones the build sheet's
# visuals, tooltips and table views read; the hospital name is kept on the fact rows so a row whose CCN is not
# in vw_hospital still shows a name (D30). The survey export is split by measure type: stars with their peer
# statistics, answer percentages with the four columns the collapsed matrix shows; linear mean scores are not
# on the sheet and are dropped.
TABLES: dict[str, tuple[str, tuple[str, ...], dict[str, str] | None]] = {
    "hospital": (
        "vw_hospital",
        (
            "hospital_id hospital_name city hospital_type is_critical_access overall_rating health_system "
            "system_mapping_source has_hrrp_rows has_unplanned_rows has_penalty_rows has_hcahps_rows has_mspb_rows"
        ).split(),
        None,
    ),
    "hrrp_scorecard": (
        "vw_hrrp_scorecard",
        (
            "hospital_id hospital_name measure_id condition_code measure_name program_fy period_label "
            "excess_readmission_ratio discharges readmissions reported_flag not_reported_reason discharges_reason "
            "footnote_codes excess_flag low_volume_flag state_rank state_peer_n state_z state_peer_median "
            "state_tukey_outlier national_percentile national_quartile national_median rank_basis"
        ).split(),
        None,
    ),
    "system_scorecard": (
        "vw_system_scorecard",
        (
            "health_system system_mapping_source measure_id condition_code program_fy period_label "
            "hospitals_with_rows hospitals_reporting hospitals_in_weighted_mean weighted_ratio simple_mean_ratio "
            "count_above_1 discharges_in_weighted_mean note"
        ).split(),
        None,
    ),
    "unplanned_visits": (
        "vw_unplanned_visits",
        (
            "hospital_id hospital_name measure_id measure_name condition_code unit period_label score "
            "lower_estimate higher_estimate denominator comparison_category comparison_label reported_flag "
            "not_reported_reason footnote_codes footnote_texts"
        ).split(),
        None,
    ),
    "penalty": (
        "vw_penalty",
        (
            "hospital_id hospital_name program_fy fy_label ratio_file_fy_matches payment_adjustment_factor "
            "penalty_pct penalty_pct_published reduction_flag at_cap_flag dual_proportion cms_peer_group "
            "measures_eligible measures_with_penalty_indicator state_rank state_peer_n state_median_penalty_pct "
            "national_percentile national_peer_n national_median_penalty_pct penalty_uncapped_pct "
            "penalty_recomputed_pct recompute_residual_pct recompute_matches cap_binds_flag conditions_contributing "
            "top_contributing_condition top_contribution_share_pct penalty_basis"
        ).split(),
        None,
    ),
    "hospital_summary": (
        "vw_hospital_summary",
        (
            "hospital_id program_fy period_label hrrp_status measures_with_rows measures_reported measures_above_one "
            "measures_at_or_below_one measures_low_volume measures_unknown_volume measures_state_tukey_outlier "
            "lowest_ratio_condition lowest_ratio highest_ratio_condition highest_ratio low_volume_threshold"
        ).split(),
        None,
    ),
    "penalty_measure": (
        "vw_penalty_measure",
        (
            "hospital_id program_fy measure_id condition_code eligible_discharges eligible_discharges_reason "
            "supplemental_err cms_peer_group_median_err excess_vs_peer_median penalty_indicator drg_payment_ratio "
            "drg_payment_ratio_reason neutrality_modifier penalty_contribution_pct contribution_share_pct contribution_rank "
            "pdc_excess_readmission_ratio pdc_ratio_file_loaded pdc_ratio_matches"
        ).split(),
        None,
    ),
    "hcahps_star": (
        "vw_hcahps",
        (
            "hospital_id measure_id measure_short_name question_group measure_type better_direction period_label "
            "value not_reported_reason footnote_texts state_rank state_peer_n state_median national_median "
            "national_percentile rank_basis"
        ).split(),
        {"measure_type": "star"},
    ),
    "hcahps_percent": (
        "vw_hcahps",
        "hospital_id measure_id measure_short_name question_group better_direction value state_median".split(),
        {"measure_type": "percent"},
    ),
    "mspb": (
        "vw_mspb",
        (
            "hospital_id hospital_name period_label score reported_flag not_reported_reason score_above_one_flag "
            "footnote_texts state_rank state_peer_n state_median national_median national_percentile "
            "national_quartile rank_basis"
        ).split(),
        None,
    ),
    "hrrp_trend": (
        "vw_hrrp_trend",
        (
            "hospital_id hospital_name measure_id condition_code program_fy period_label excess_readmission_ratio "
            "discharges low_volume_flag not_reported_reason prior_fy prior_period_label prior_ratio prior_discharges "
            "ratio_change change_status state_median prior_state_median method_break_flag break_note"
        ).split(),
        None,
    ),
    "coverage": ("vw_coverage", "hospital_id hospital_type dataset reason".split(), None),
    # one row: the thresholds the mart read, from the same run as the other exports; the page shows the recompute
    # tolerance beside the M12 check from here and never from a typed constant
    "settings": (
        "vw_scope_settings",
        "states low_volume_threshold min_peers_for_z outlier_fence_multiplier method_break_after_fy penalty_recompute_tolerance_pct current_hrrp_fy".split(),
        None,
    ),
    "data_quality": (
        "vw_data_quality",
        "source layer_order layer rows source_file source_modified loaded_at".split(),
        None,
    ),
}

# The screenshot targets: page, URL hash and viewport. Page 2 needs a hospital; the rule picks one without
# ranking anything: the first by name (then CCN) among the hospitals with rows in every source.
VIEWPORTS = {1: (1440, 2280), 2: (1440, 4963), 3: (1440, 4966)}
CHROME_CANDIDATES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
ALL_SOURCE_FLAGS = ("has_hrrp_rows", "has_unplanned_rows", "has_penalty_rows", "has_hcahps_rows", "has_mspb_rows")


class PreviewError(RuntimeError):
    """A value in an export does not fit the type the page expects."""


def read_export(stem: str, exports_dir: Path = EXPORTS_DIR) -> tuple[list[str], list[dict[str, str]]]:
    path = exports_dir / f"{stem}.csv"
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def typed(column: str, text: str, where: str):
    """Blank -> None; the numeric columns -> int or float; anything else -> the text unchanged."""
    if text == "":
        return None
    if column in INTEGER_COLUMNS:
        try:
            return int(text)
        except ValueError as exc:
            raise PreviewError(f"{where}: column {column} holds {text!r}, expected a whole number") from exc
    if column in DECIMAL_COLUMNS:
        try:
            return float(text)
        except ValueError as exc:
            raise PreviewError(f"{where}: column {column} holds {text!r}, expected a decimal number") from exc
    return text


def dictionary_encode(columns: list[str], rows: list[list], min_rows: int = 50) -> dict[str, list[str]]:
    """Replace, in place, the values of a repetitive text column by indexes into a sorted list of its distinct
    values, and return those lists by column. The page expands them on load; the file shrinks by about half
    because a measure name or a footnote text is then written once, not once per row."""
    dictionaries: dict[str, list[str]] = {}
    if len(rows) < min_rows:
        return dictionaries
    for i, column in enumerate(columns):
        if column in INTEGER_COLUMNS or column in DECIMAL_COLUMNS:
            continue
        values = [r[i] for r in rows if r[i] is not None]
        distinct = sorted(set(values))
        if not values or len(distinct) > len(rows) / 4:
            continue
        index = {v: k for k, v in enumerate(distinct)}
        for r in rows:
            if r[i] is not None:
                r[i] = index[r[i]]
        dictionaries[column] = distinct
    return dictionaries


def build_payload(exports_dir: Path = EXPORTS_DIR) -> dict:
    """Read the exports and return the data the page embeds: trimmed, typed, column-oriented tables plus facts
    about the files they came from (row and column counts, the load time the export carries)."""
    tables: dict[str, dict] = {}
    sources: dict[str, dict] = {}
    cache: dict[str, tuple[list[str], list[dict[str, str]]]] = {}
    for name, (stem, columns, row_filter) in TABLES.items():
        if stem not in cache:
            cache[stem] = read_export(stem, exports_dir)
        header, rows = cache[stem]
        missing = [c for c in columns if c not in header]
        if missing:
            raise PreviewError(f"{stem}.csv lacks the columns {missing}")
        kept = [r for r in rows if row_filter is None or all(r[k] == v for k, v in row_filter.items())]
        typed_rows = [[typed(c, r[c], f"{stem}.csv row {i + 2}") for c in columns] for i, r in enumerate(kept)]
        tables[name] = {
            "source": stem,
            "columns": list(columns),
            "rows": typed_rows,
            "dict": dictionary_encode(columns, typed_rows),
            "filter": row_filter,
        }
        sources.setdefault(stem, {"rows": len(rows), "columns": len(header), "columns_kept": []})
        sources[stem]["columns_kept"] = sorted(set(sources[stem]["columns_kept"]) | set(columns))
    dq = cache["vw_data_quality"][1]
    loaded_at = max((r["loaded_at"] for r in dq if r["loaded_at"]), default=None)
    return {
        "generator": "hqbi preview (src/hqbi/preview.py)",
        "built_from": "exports/ (the committed CSV exports of the mart views)",
        "sheet": "bi/DASHBOARD_BUILD_SHEET.md",
        "loaded_at": loaded_at,
        "sources": sources,
        "tables": tables,
    }


def demo_hospital(payload: dict) -> str:
    """The hospital the page 2 screenshot opens: first by name, then CCN, among those with rows in every source."""
    table = payload["tables"]["hospital"]
    idx = {c: i for i, c in enumerate(table["columns"])}
    full = [r for r in table["rows"] if all(r[idx[f]] == 1 for f in ALL_SOURCE_FLAGS)]
    if not full:
        raise PreviewError("no hospital has rows in every source; the page 2 screenshot needs one")
    full.sort(key=lambda r: (r[idx["hospital_name"]], r[idx["hospital_id"]]))
    return full[0][idx["hospital_id"]]


def render_html(payload: dict, template_path: Path = TEMPLATE_PATH) -> str:
    template = template_path.read_text(encoding="utf-8")
    if template.count(DATA_TOKEN) != 1:
        raise PreviewError(f"{template_path.name} must contain {DATA_TOKEN} exactly once")
    data = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    # The JSON sits inside a <script> element: a "</" in a data value must not be able to close it.
    data = data.replace("</", "<\\/")
    return template.replace(DATA_TOKEN, data)


def write_preview(dest: Path = PREVIEW_PATH, exports_dir: Path = EXPORTS_DIR, verbose: bool = True) -> Path:
    payload = build_payload(exports_dir)
    html = render_html(payload)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(html, encoding="utf-8", newline="\n")
    if verbose:
        rows = sum(len(t["rows"]) for t in payload["tables"].values())
        print(f"wrote {dest.relative_to(REPO_ROOT)}: {len(html.encode('utf-8')):,} bytes, {rows:,} rows in {len(payload['tables'])} tables")
        print(f"page 2 screenshot hospital: {demo_hospital(payload)} (first by name among hospitals with rows in every source)")
    return dest


def screenshot_targets(payload: dict) -> list[tuple[str, str, int, int]]:
    """(file name, URL hash, width, height) for the three pages."""
    hospital = demo_hospital(payload)
    return [
        ("page1.png", "#page=1&measure=HF&theme=light", *VIEWPORTS[1]),
        ("page2.png", f"#page=2&hospital={hospital}&theme=light&open=all", *VIEWPORTS[2]),
        ("page3.png", "#page=3&dataset=hrrp&trend=HF&theme=light&open=all", *VIEWPORTS[3]),
    ]


def find_chrome(explicit: str | None = None) -> str:
    for candidate in ((explicit,) if explicit else CHROME_CANDIDATES):
        found = shutil.which(candidate)
        if found:
            return found
    raise PreviewError("no Chrome or Chromium on PATH; pass --chrome /path/to/chrome")

CHROME_FLAGS = ("--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1")


def _render_page(binary: str, url: str, width: int, height: int, out: Path, budget_ms: int = 5000) -> None:
    """Screenshot one URL with a headless Chrome at a fixed window size into ``out``. Chrome writes a temporary file
    beside it, moved into place only on success, so a failed or timed-out render leaves a tracked PNG as it was."""
    tmp = out.with_name(out.name + ".rendering.png")
    tmp.unlink(missing_ok=True)
    cmd = [binary, *CHROME_FLAGS, f"--window-size={width},{height}", f"--virtual-time-budget={budget_ms}", f"--screenshot={tmp}", url]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    except subprocess.TimeoutExpired as exc:
        tmp.unlink(missing_ok=True)
        raise PreviewError(f"rendering {out.name} timed out") from exc
    if result.returncode != 0 or not tmp.exists():
        tmp.unlink(missing_ok=True)
        raise PreviewError(f"rendering {out.name} failed (exit {result.returncode}): {result.stderr.strip()[-400:]}")
    os.replace(tmp, out)


def _page_height(binary: str, url: str, width: int, height: int, budget_ms: int = 5000) -> int:
    """The height the preview records for itself (data-height on <html>, written once its charts are drawn) when
    laid out in a window of this size; the screenshot viewport must be at least this tall (D78)."""
    cmd = [binary, *CHROME_FLAGS, f"--window-size={width},{height}", f"--virtual-time-budget={budget_ms}", "--dump-dom", url]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    except subprocess.TimeoutExpired as exc:
        raise PreviewError(f"measuring {url} timed out") from exc
    if result.returncode != 0:
        raise PreviewError(f"measuring {url} failed (exit {result.returncode}): {result.stderr.strip()[-400:]}")
    found = re.search(r'<html[^>]*\sdata-height="(\d+)"', result.stdout)
    if not found:
        raise PreviewError(f"{url} did not record its height (data-height on <html>); did the page render?")
    return int(found.group(1))


def _page_overflows(binary: str, url: str, width: int, height: int, budget_ms: int = 5000) -> bool:
    """True when the page's own load script marked its title with [OVERFLOW] (content past the fixed frame)."""
    cmd = [binary, *CHROME_FLAGS, f"--window-size={width},{height}", f"--virtual-time-budget={budget_ms}", "--dump-dom", url]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    except subprocess.TimeoutExpired as exc:
        raise PreviewError(f"checking {url} for overflow timed out") from exc
    if result.returncode != 0:
        raise PreviewError(f"checking {url} for overflow failed (exit {result.returncode}): {result.stderr.strip()[-400:]}")
    title = re.search(r"<title>(.*?)</title>", result.stdout, flags=re.S)
    return bool(title and "[OVERFLOW]" in title.group(1))


def screenshots(
    preview: Path = PREVIEW_PATH,
    dest_dir: Path = SCREENSHOTS_DIR,
    chrome: str | None = None,
    exports_dir: Path = EXPORTS_DIR,
    verbose: bool = True,
) -> list[Path]:
    """Render each page of the committed preview with a headless Chrome and save one PNG per page."""
    if not preview.exists():
        raise PreviewError(f"{preview} is missing; run `make preview` first")
    binary = find_chrome(chrome)
    payload = build_payload(exports_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, fragment, width, height in screenshot_targets(payload):
        out = dest_dir / name
        url = preview.resolve().as_uri() + fragment
        tall = _page_height(binary, url, width, height)
        if tall > height:
            raise PreviewError(f"{name}: the page is {tall} px tall at {width} px wide, taller than its viewport ({height}); "
                               f"set VIEWPORTS[{name[4]}] to at least {tall} in src/hqbi/preview.py and run `make screenshots` again")
        _render_page(binary, url, width, height, out)
        written.append(out)
        if verbose:
            print(f"wrote {out.relative_to(REPO_ROOT)} ({out.stat().st_size:,} bytes) from {fragment}")
    return written


def media(dest_dir: Path = MEDIA_DIR, chrome: str | None = None, verbose: bool = True) -> list[Path]:
    """Render the hand-written pages under docs/media/ (the social preview card and the architecture slide) to
    PNG beside their source, each at the size MEDIA fixes, with a headless Chrome."""
    binary = find_chrome(chrome)
    written = []
    for name, width, height in MEDIA:
        src = dest_dir / f"{name}.html"
        if not src.exists():
            raise PreviewError(f"{src} is missing")
        out = dest_dir / f"{name}.png"
        url = src.resolve().as_uri()
        if _page_overflows(binary, url, width, height):
            raise PreviewError(f"{src.name} spills past its {width}x{height} frame (its load script marked the title); shorten the text before rendering")
        _render_page(binary, url, width, height, out)
        written.append(out)
        if verbose:
            print(f"wrote {out.relative_to(REPO_ROOT)} ({out.stat().st_size:,} bytes, {width}x{height})")
    return written
