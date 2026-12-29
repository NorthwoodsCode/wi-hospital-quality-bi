"""T19: docs/REQUESTS.md (BUILD_SPEC_ADDENDUM Phase 11) carries its label line verbatim; every query, view,
column, data value, rule code (M, D, ADR, T), build-sheet visual, setting and path it names exists; and it holds
no number from the data: no percentage, no decimal, no digit at all outside the reference tokens (C4). No
database: the checks read the repository's own files and the committed exports.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import yaml

from hqbi.config import EXPORTS_DIR, REPO_ROOT, SQL_DIR
from hqbi.seedmap import ALLOWED_SOURCES, INDEPENDENT, UNREVIEWED

DOCS = REPO_ROOT / "docs"
REQUESTS = DOCS / "REQUESTS.md"
LABEL = "Illustrative requests, written for this repository. They are not from any organization."
VALUE_COLUMNS = {"vw_coverage": ("reason", "dataset"), "vw_hospital": ("system_mapping_source", "health_system"),
                 "vw_hrrp_trend": ("change_status",), "vw_penalty_measure": ("drg_payment_ratio_reason",)}
REFERENCE_TOKENS = [
    r"\bRQ\d\b", r"\bQ\d{2}\b", r"\bM\d{1,2}\b", r"\bD\d{1,2}\b", r"\bT\d{1,2}\b", r"\bH\d[a-z]?\b", r"\bADR \d{4}\b",
    r"\bahrq_\d{4}\b", r"\bpages?\s+\d(?:\s+visuals?\s+\d+(?:(?:,|\s+and|\s+to)\s+\d+)*|\s+and\s+\d)?\b", r"\bC\d\b",
    r"^\d\. ",   # the numbered "questions back" list markers
]


def _text() -> str:
    return REQUESTS.read_text(encoding="utf-8")


def _entries(text: str) -> list[str]:
    return re.split(r"^## RQ\d", text, flags=re.M)[1:]


def _mart_objects() -> dict[str, str]:
    """view or helper name -> the SQL file that defines it."""
    out = {}
    for f in sorted((SQL_DIR / "40_mart").glob("*.sql")):
        for name in re.findall(r"(?:VIEW|TABLE)\s+mart\.(\w+)", f.read_text(encoding="utf-8")):
            out[name] = f.name
    return out


def _known_names() -> set[str]:
    known = {"NULL", UNREVIEWED, INDEPENDENT, *ALLOWED_SOURCES}   # the seed map's vocabulary, whether or not the data uses every value yet
    for p in EXPORTS_DIR.glob("vw_*.csv"):
        with p.open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            known.update(reader.fieldnames or [])
            cols = VALUE_COLUMNS.get(p.stem)
            if cols:
                for row in reader:
                    known.update(row[c] for c in cols if row[c])
    known.update(yaml.safe_load((REPO_ROOT / "config" / "settings.yml").read_text(encoding="utf-8")).keys())
    return known


def test_t19_label_line_is_the_first_line_under_the_title():
    lines = [ln for ln in _text().splitlines() if ln.strip()]
    assert lines[0].startswith("# "), "the file starts with its title"
    assert lines[1] == LABEL, f"the line under the title must be the label, verbatim: {lines[1]!r}"


def test_t19_five_entries_each_with_the_six_parts_and_a_role():
    entries = _entries(_text())
    assert len(entries) == 5, "RQ1 to RQ5"
    parts = ["**Request as asked.**", "**Questions back.**", "**Agreed definition.**", "**Answered by.**", "**Caveats.**",
             "**What this data cannot answer.**"]
    for e in entries:
        head = e.splitlines()[0]
        assert re.search(r'^ "[^"]+" \([a-z\- ]+\)$', head), f"heading is the quoted ask and a role in parentheses: {head!r}"
        positions = [e.find(p) for p in parts]
        assert all(p >= 0 for p in positions), f"an entry lacks one of the six parts: {head}"
        assert positions == sorted(positions), f"the six parts are in order: {head}"
        questions = re.findall(r"^\d\. ", e[positions[1]:positions[2]], flags=re.M)
        assert 2 <= len(questions) <= 4, f"two to four questions back: {head} has {len(questions)}"
    assert "declined" in entries[4], "RQ5 is the example of declining part of a request"


MERMAID_FENCE = re.compile(r"^```mermaid\n.*?^```$", flags=re.S | re.M)   # only a Mermaid block is exempt from the name check


def _missing_names(text: str) -> list[str]:
    """Backticked tokens that name nothing: a make target, a mart object or column, a path, or a data or settings
    name. A fenced Mermaid block is skipped here (its text is a diagram, not a name); every other rule of T19, the
    digit rule included, still reads it, and any other fenced block is checked like prose."""
    objects = _mart_objects()
    known = _known_names()
    prose = MERMAID_FENCE.sub(" ", text)
    prose = re.sub(r"^```\w*$", " ", prose, flags=re.M)   # any other fence keeps its content, only the fence lines go
    missing = []
    for token in sorted(set(re.findall(r"`([^`]+)`", prose))):
        if token.startswith("make "):
            target = token.split()[1]
            ok = re.search(rf"^{re.escape(target)}:", (REPO_ROOT / "Makefile").read_text(encoding="utf-8"), flags=re.M)
        elif token.startswith("mart."):
            name, *col = token.split(".")[1:]
            ok = name in objects and (not col or re.search(rf"\b{re.escape(col[0])}\b", (SQL_DIR / "40_mart" / objects[name]).read_text(encoding="utf-8")) is not None)
        elif "/" in token or token.endswith(".md") or token.endswith(".yml"):
            ok = (DOCS / token).exists() or (REPO_ROOT / token).exists()
        else:
            ok = token in known
        if not ok:
            missing.append(f"`{token}`")
    return missing


def test_t19_every_query_view_rule_visual_and_name_exists():
    text = _text()
    missing = []
    for q in sorted(set(re.findall(r"\bQ(\d{2})\b", text))):
        if not list((SQL_DIR / "queries").glob(f"Q{q}_*.sql")):
            missing.append(f"Q{q}")
    methodology = (DOCS / "METHODOLOGY.md").read_text(encoding="utf-8")
    for m in sorted(set(re.findall(r"\bM(\d{1,2})\b", text)), key=int):
        if not re.search(rf"^## .*\(M{m}\)", methodology, flags=re.M):
            missing.append(f"M{m}")
    deviations = (DOCS / "DEVIATIONS.md").read_text(encoding="utf-8")
    for d in sorted(set(re.findall(r"\bD(\d{1,2})\b", text)), key=int):
        if f"| D{d} |" not in deviations:
            missing.append(f"D{d}")
    walkthrough = (DOCS / "WALKTHROUGH.md").read_text(encoding="utf-8")
    for t in sorted(set(re.findall(r"\bT(\d{1,2})\b", text)), key=int):
        if f"| **T{t}** |" not in walkthrough:
            missing.append(f"T{t}")
    for adr in sorted(set(re.findall(r"\bADR (\d{4})\b", text))):
        if not list((DOCS / "adr").glob(f"{adr}-*.md")):
            missing.append(f"ADR {adr}")
    sheet = (REPO_ROOT / "bi" / "DASHBOARD_BUILD_SHEET.md").read_text(encoding="utf-8")
    pages = {int(m.group(1)): m.start() for m in re.finditer(r"^## \d\. Page (\d) ", sheet, flags=re.M)}
    for page, spec in re.findall(r"\bpage\s+(\d)\s+visuals?\s+(\d+(?:(?:,\s*|\s+and\s+|\s+to\s+)\d+)*)", text):
        page = int(page)
        wanted = set()
        for a, b in re.findall(r"(\d+)\s+to\s+(\d+)", spec):
            wanted.update(range(int(a), int(b) + 1))
        wanted.update(int(n) for n in re.findall(r"\d+", spec))
        start = pages[page]
        end = min([s for s in pages.values() if s > start] + [len(sheet)])
        rows = {int(n) for n in re.findall(r"^\| (\d+) \|", sheet[start:end], flags=re.M)}
        for v in sorted(wanted - rows):
            missing.append(f"page {page} visual {v}")
    missing.extend(_missing_names(text))
    assert not missing, "REQUESTS.md names things that do not exist: " + ", ".join(missing)


def test_t19_no_percentage_decimal_or_other_number_from_the_data():
    text = _text()
    assert "%" not in text, "no percentage (C4): point at the query that holds it"
    assert not re.search(r"\d\.\d", text), "no decimal number (C4)"
    stripped = text
    for pat in REFERENCE_TOKENS:
        stripped = re.sub(pat, " ", stripped, flags=re.M)
    leftovers = sorted(set(re.findall(r"\S*\d\S*", stripped)))
    assert not leftovers, f"digits outside the reference tokens (a count, a year, a value?): {leftovers}"


def test_t19_name_check_skips_only_mermaid_fences():
    """A diagram is not a name; a code fence of any other kind is still checked."""
    assert _missing_names('```mermaid\nflowchart LR\n    a["`mart.not_a_view`"]\n```\n') == []
    assert _missing_names("```sql\nSELECT * FROM `mart.not_a_view`\n```\n") == ["`mart.not_a_view`"]
    assert _missing_names("prose naming `mart.not_a_view` outside any fence") == ["`mart.not_a_view`"]
