"""Write docs/FINDINGS.md and the generated blocks of README.md from query output (BUILD_SPEC C4: no hand-typed
numbers). Each finding is one SQL file in sql/findings/, with directives in its header comment:

    -- title: <section heading>
    -- template: <sentence with {column} placeholders, rendered once per result row>   (optional: else a table)
    -- note: <caveat line printed under the section>                                     (optional)
    -- readme: yes | first                                                                (optional: every sentence, or only the first, also in README)

Numbers are formatted here (thousands separators, percentages as given); nothing is computed in Python.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from hqbi import db
from hqbi.config import DOCS_DIR, MANIFEST_PATH, REPO_ROOT, SQL_DIR, datasets_config, settings
from hqbi.catalog import load_manifest
from hqbi.run_sql import split_batches

FINDINGS_DIR = SQL_DIR / "findings"
DIRECTIVE_RE = re.compile(r"^--\s*(title|template|note|readme):\s*(.*)$", re.MULTILINE)
README_BLOCKS = ("findings", "sources", "status")
BLOCK_RE = {name: re.compile(rf"(<!-- hqbi:{name}:start -->)(.*?)(<!-- hqbi:{name}:end -->)", re.DOTALL) for name in README_BLOCKS}


# Columns whose integers are labels, not counts: they render without thousands separators. A column counts as a
# label when its name ends in one of these tokens (program_fy, fiscal_year, hospital_id, footnote_code, measure_key,
# zip_code). Name count columns so they do not end that way (rows_with_footnote, not rows_with_code); a unit test
# scans sql/findings/ for the mistake.
PLAIN_INT_RE = re.compile(r"(^|_)(fy|year|id|code|key|zip)$", re.IGNORECASE)
README_MODES = ("yes", "first", "no")
README_FINDINGS = 3


def fmt(value, column: str = "") -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value) if PLAIN_INT_RE.search(column or "") else f"{value:,}"
    if isinstance(value, Decimal):
        return f"{value:,.{max(0, -value.as_tuple().exponent)}f}" if value == value.to_integral_value() and value.as_tuple().exponent >= 0 else f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    return str(value).replace("|", "\\|")


def parse_directives(text: str) -> dict[str, str]:
    return {k: v.strip() for k, v in DIRECTIVE_RE.findall(text)}


def run_finding(conn, path: Path) -> tuple[dict[str, str], list[str], list[tuple]]:
    text = path.read_text(encoding="utf-8")
    directives = parse_directives(text)
    if "title" not in directives:
        raise SystemExit(f"{path.name}: missing '-- title:' directive")
    cur = conn.cursor()
    rows: list[tuple] = []
    columns: list[str] = []
    for batch in split_batches(text):
        cur.execute(batch)
        if cur.description:
            columns = [d[0] for d in cur.description]
            rows = cur.fetchall()
    return directives, columns, rows


def render_table(columns: list[str], rows: list[tuple]) -> list[str]:
    if not rows:
        return ["No rows.", ""]
    out = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    out += ["| " + " | ".join("" if v is None else fmt(v, c) for c, v in zip(columns, r)) + " |" for r in rows]   # empty cell = NULL
    return out + [""]


def render_sentences(template: str, columns: list[str], rows: list[tuple]) -> list[str]:
    if not rows:
        return ["No rows.", ""]
    out = []
    for r in rows:
        values = {c: fmt(v, c) for c, v in zip(columns, r)}
        try:
            out.append("- " + template.format(**values))
        except KeyError as exc:
            raise SystemExit(f"template placeholder {exc} is not a column of the result ({columns})") from exc
    return out + [""]


def render_finding(directives: dict[str, str], columns: list[str], rows: list[tuple]) -> list[str]:
    body = render_sentences(directives["template"], columns, rows) if "template" in directives else render_table(columns, rows)
    note = [f"*{directives['note']}*", ""] if directives.get("note") else []
    return body + note


def sources_block(manifest: dict, cfg: dict) -> list[str]:
    out = ["| Source | Dataset | Refreshed by CMS | Downloaded | Rows |", "|---|---|---|---|---|"]
    for key, entry in sorted(manifest["datasets"].items()):
        ds = cfg["datasets"][key]
        if entry.get("source") == "cms_zip":
            source, link = "CMS.gov, IPPS final rule", entry.get("source_page") or entry["download_url"]
        elif entry.get("source") == "pdc_archive":
            source, link = "CMS Provider Data Catalog archive", entry.get("source_page") or entry["download_url"]
        else:
            source, link = "CMS Provider Data Catalog", f"{manifest['api_base'].rsplit('/api/', 1)[0]}/dataset/{entry['id']}"
        out.append(f"| {source} | [{ds['verified_title']}]({link}) (`{key}`) | {entry['modified']} | {str(entry['downloaded_at'])[:10]} | {entry['rows']:,} |")
    st = settings()
    out.append(f"| AHRQ | [Compendium of U.S. Health Systems, hospital linkage file]({st.get('ahrq_source_url', '')}) | 2023 compendium | owner download (DEVIATIONS D11) | seed map, see `data/seed/` |")
    return out


def status_block(conn) -> list[str]:
    cur = conn.cursor()
    cur.execute("SELECT source, layer, [rows], source_modified FROM mart.vw_data_quality ORDER BY source, layer_order")
    rows = cur.fetchall()
    cur.execute("SELECT f.program_fy, MIN(p.period_label) FROM dw.fact_hrrp f JOIN dw.dim_period p ON p.period_key = f.period_key "
                "GROUP BY f.program_fy ORDER BY f.program_fy")
    years = [f"FY {fy} (performance period {period.strip()})" for fy, period in cur.fetchall()]
    out = ["HRRP program " + ", ".join(years) + ".", "", "| Source | Layer | Rows |", "|---|---|---|"]
    out += [f"| {s} | {layer} | {n:,} |" for s, layer, n, _m in rows]
    return out


def replace_block(readme: str, name: str, lines: list[str]) -> str:
    m = BLOCK_RE[name].search(readme)
    if not m:
        raise SystemExit(f"README.md has no <!-- hqbi:{name}:start --> ... <!-- hqbi:{name}:end --> block")
    return readme[: m.start()] + m.group(1) + "\n" + "\n".join(lines) + "\n" + m.group(3) + readme[m.end():]


def write_findings(docs_dir: Path = DOCS_DIR, readme_path: Path | None = None) -> Path:
    """Render every finding; `docs_dir` and `readme_path` let a test write to a scratch copy."""
    st = settings()
    cfg = datasets_config()
    manifest = load_manifest()
    files = sorted(FINDINGS_DIR.glob("F*.sql"))
    if not files:
        raise SystemExit("sql/findings/ holds no F*.sql files")
    doc = ["# Findings", "",
           "Every number on this page is written by `make findings` from the SQL in `sql/findings/`; nothing is typed by hand (C4).",
           f"Scope: hospitals in {', '.join(st['states'])}. Each finding names its measure, performance period and HRRP program fiscal year.",
           "An excess readmission ratio above 1.0 means more readmissions than expected for that hospital's patients; it is a",
           "risk-standardised ratio, not a raw rate (M1). State peers are hospitals in the same state reporting the measure, not",
           "CMS peer groups (M3). Rows with fewer discharges than the low-volume threshold are flagged and left out of peer",
           "statistics (M2); critical access hospitals are outside HRRP by design (M8).", ""]
    readme_findings: list[str] = []
    with db.connect() as conn:
        for path in files:
            directives, columns, rows = run_finding(conn, path)
            doc += [f"## {directives['title']}", "", f"Query: `sql/findings/{path.name}`", ""]
            body = render_finding(directives, columns, rows)
            doc += body
            mode = directives.get("readme", "no").lower()
            if mode not in README_MODES:
                raise SystemExit(f"{path.name}: '-- readme: {mode}' is not one of {README_MODES}")
            if mode in ("yes", "first"):
                if "template" not in directives:
                    raise SystemExit(f"{path.name}: a 'readme: {mode}' finding needs a '-- template:' sentence")
                sentences = [l for l in body if l.startswith("- ")]
                if not sentences:
                    raise SystemExit(f"{path.name}: 'readme: {mode}' finding returned no rows; the README would lose a finding (C4)")
                readme_findings += sentences if mode == "yes" else sentences[:1]
        status = status_block(conn)
    if len(readme_findings) != README_FINDINGS:
        raise SystemExit(f"README needs exactly {README_FINDINGS} finding sentences (BUILD_SPEC §16), got {len(readme_findings)}; "
                         "adjust the 'readme:' directives in sql/findings/")
    doc += ["## Data sources", ""] + sources_block(manifest, cfg) + [""]

    # Every README block is prepared before either file is written, so a missing marker leaves both untouched.
    readme_path = readme_path or REPO_ROOT / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    readme = replace_block(readme, "findings", readme_findings)
    readme = replace_block(readme, "sources", sources_block(manifest, cfg))
    readme = replace_block(readme, "status", status)

    docs_dir.mkdir(parents=True, exist_ok=True)
    dest = docs_dir / "FINDINGS.md"
    dest.write_text("\n".join(doc).rstrip() + "\n", encoding="utf-8")
    readme_path.write_text(readme, encoding="utf-8")
    shown = dest.relative_to(REPO_ROOT) if dest.is_relative_to(REPO_ROOT) else dest
    print(f"wrote {shown} ({len(files)} findings) and the generated README blocks")
    return dest
