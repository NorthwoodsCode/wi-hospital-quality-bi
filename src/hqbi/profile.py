"""Write docs/DATA_PROFILE.md from the raw files listed in data/manifest.json (BUILD_SPEC §12, Phase 1).

Every number in the profile comes from one pass over each raw CSV, read as strings. The output is
deterministic for a given set of files so the committed profile only changes when the data does.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

from hqbi.catalog import header_diff, load_manifest
from hqbi.config import DOCS_DIR, REPO_ROOT, datasets_config, settings
from hqbi.reader import read_rows

# Numeric grammar: optional minus, digits, optional decimal part. Anything else ('+5', '1,234', '.5',
# '1e3', padded spaces) is listed as a non-numeric value on purpose, so nothing is silently accepted.
NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")
DATE_PATTERNS = (
    ("MM/DD/YYYY", re.compile(r"^\d{2}/\d{2}/\d{4}$")),
    ("M/D/YYYY", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
    ("YYYY-MM-DD", re.compile(r"^\d{4}-\d{2}-\d{2}$")),
)
MAX_CATEGORICAL = 40   # columns with at most this many distinct values get a full value table
MAX_DATE_LIST = 12
FACILITY_ID = "Facility ID"
STATE = "State"
HOSPITAL_TYPE = "Hospital Type"
# Identifiers and codes look numeric but are not measurements: never profiled as numeric.
ID_COLUMNS = {FACILITY_ID, "ZIP Code", "Telephone Number"}
CODE_TOKENS = ("footnote", "measure id")


class ColumnProfile:
    def __init__(self, name: str) -> None:
        self.name = name
        self.values: Counter[str] = Counter()
        self.scope_values: Counter[str] = Counter()
        self.max_len = 0

    def add(self, value: str, in_scope: bool) -> None:
        self.values[value] += 1
        if in_scope:
            self.scope_values[value] += 1
        if len(value) > self.max_len:
            self.max_len = len(value)

    # derived -------------------------------------------------------------
    @property
    def nonempty(self) -> int:
        return sum(c for v, c in self.values.items() if v != "")

    @property
    def distinct(self) -> int:
        return len([v for v in self.values if v != ""])

    def numeric_values(self) -> list[str]:
        return [v for v in self.values if v != "" and NUM_RE.match(v)]

    def numeric_rows(self) -> int:
        return sum(self.values[v] for v in self.numeric_values())

    def non_numeric(self) -> list[tuple[str, int]]:
        return sorted(((v, c) for v, c in self.values.items() if v != "" and not NUM_RE.match(v)),
                      key=lambda vc: (-vc[1], vc[0]))

    def date_patterns(self) -> Counter[str]:
        out: Counter[str] = Counter()
        for v, c in self.values.items():
            if v == "":
                continue
            for label, rx in DATE_PATTERNS:
                if rx.match(v):
                    out[label] += c
                    break
        return out

    def classify(self) -> str:
        """Class by the mix of *distinct* values, so a column where sentinels outnumber numbers
        (e.g. 10,000 "N/A" against 1,000 distinct counts) is still numeric and its sentinels are listed."""
        n = self.nonempty
        if n == 0:
            return "empty"
        if self.name in ID_COLUMNS:
            return "id"
        if any(tok in self.name.casefold() for tok in CODE_TOKENS):
            return "code"
        d = self.distinct
        if len(self.date_values()) / d >= 0.5:
            return "date"
        if len(self.numeric_values()) / d >= 0.5:
            return "numeric"
        if d <= MAX_CATEGORICAL:
            return "categorical"
        return "text"

    def date_values(self) -> list[str]:
        return [v for v in self.values if v != "" and any(rx.match(v) for _, rx in DATE_PATTERNS)]


def _decimals(v: str) -> int:
    return len(v.split(".")[1]) if "." in v else 0


def _fmt_num(v: str) -> str:
    return v


HOSPITAL_CCN = "Hospital CCN"   # the CCN column of the IPPS supplemental files (no State column there)


def scope_ccns_from_hgi(entries: dict, states: list[str]) -> set[str]:
    """CCNs of the in-scope hospitals in the general-information file, for files that carry no State column."""
    entry = entries.get("hgi")
    if not entry:
        return set()
    path = REPO_ROOT / entry["file"]
    if not path.exists():
        return set()
    it = read_rows(path, entry.get("layout"))
    header = next(it)
    idx = {h: i for i, h in enumerate(header)}
    if FACILITY_ID not in idx or STATE not in idx:
        return set()
    return {row[idx[FACILITY_ID]].strip() for row in it if len(row) > max(idx[FACILITY_ID], idx[STATE]) and row[idx[STATE]].strip() in states}


def profile_file(path: Path, natural_key: list[str], states: list[str], pairs: list[list[str]] | None = None,
                 layout: dict | None = None, scope_ccns: set[str] | None = None) -> dict:
    cols: list[ColumnProfile] = []
    key_counter: Counter[tuple] = Counter()
    pair_counts: dict[tuple[str, str], Counter[tuple[str, str]]] = {}
    rows = scope_rows = 0
    cah_ccn_34: Counter[str] = Counter()
    scope_cah_ccn_34: Counter[str] = Counter()
    scope_facilities: set[str] = set()
    ragged = 0
    reader = read_rows(path, layout)
    header = next(reader, None)
    if not header:
        raise SystemExit(f"{path}: empty file, no header row")
    width = len(header)
    cols = [ColumnProfile(h) for h in header]
    idx = {h: i for i, h in enumerate(header)}
    key_idx = [idx[k] for k in natural_key if k in idx]
    state_idx = idx.get(STATE)
    fid_idx = idx.get(FACILITY_ID) if FACILITY_ID in idx else idx.get(HOSPITAL_CCN)
    type_idx = idx.get(HOSPITAL_TYPE)
    pair_idx = [(a, b, idx[a], idx[b]) for a, b in (pairs or []) if a in idx and b in idx]
    for a, b, _, _ in pair_idx:
        pair_counts[(a, b)] = Counter()
    for row in reader:
        rows += 1
        if len(row) != width:   # padded or truncated to the header width, and counted
            ragged += 1
            row = (row + [""] * width)[:width]
        for a, b, ia, ib in pair_idx:
            pair_counts[(a, b)][(_num_state(row[ia]), _num_state(row[ib]))] += 1
        if state_idx is not None:
            in_scope = row[state_idx].strip() in states
        else:   # no State column: scope by CCN membership when the caller supplied the in-scope CCNs
            in_scope = bool(scope_ccns) and fid_idx is not None and row[fid_idx].strip() in scope_ccns
        if in_scope:
            scope_rows += 1
            if fid_idx is not None:
                scope_facilities.add(row[fid_idx])
        for i, v in enumerate(row):
            cols[i].add(v, in_scope)
        if key_idx:
            key_counter[tuple(row[i] for i in key_idx)] += 1
        if fid_idx is not None and type_idx is not None and "critical access" in row[type_idx].casefold():
            cah_ccn_34[row[fid_idx][2:4]] += 1
            if in_scope:
                scope_cah_ccn_34[row[fid_idx][2:4]] += 1
    dup_keys = {k: c for k, c in key_counter.items() if c > 1}
    return {
        "header": header,
        "rows": rows,
        "ragged": ragged,
        "scope_rows": scope_rows,
        "scope_facilities": len(scope_facilities),
        "columns": cols,
        "natural_key_present": bool(key_idx) and len(key_idx) == len(natural_key),
        "duplicate_keys": len(dup_keys),
        "duplicate_extra_rows": sum(c - 1 for c in dup_keys.values()),
        "cah_ccn_34": cah_ccn_34,
        "scope_cah_ccn_34": scope_cah_ccn_34,
        "pair_counts": pair_counts,
        "scope_by": "state" if state_idx is not None else ("ccn" if scope_ccns else None),
    }


def _num_state(v: str) -> str:
    if v == "":
        return "empty"
    return "numeric" if NUM_RE.match(v) else f"non-numeric ({v})"


def _cell(c: object) -> str:
    """One markdown table cell: pipes escaped, line breaks flattened."""
    return str(c).replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(_cell(h) for h in headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return out


def _code(v: str) -> str:
    """A data value as a code span; a value containing a backtick gets a double-backtick fence."""
    if v == "":
        return "(empty)"
    return f"`` {v} ``" if "`" in v else f"`{v}`"


def render_dataset(key: str, entry: dict, ds_cfg: dict, prof: dict, states: list[str]) -> list[str]:
    scope = "/".join(states)
    L: list[str] = []
    L.append(f"## `{key}`: {entry['title']}")
    L.append("")
    source = entry.get("source")
    direct = source in ("cms_zip", "pdc_archive")
    modified_label = {"cms_zip": "modified (HTTP Last-Modified of the ZIP)", "pdc_archive": "modified (archive snapshot date)"}.get(source, "modified (catalog)")
    meta = [
        ["dataset id", entry["id"]],
        ["resolved by", entry["resolved_by"]],
        [modified_label, entry["modified"]],
    ]
    if not direct:
        meta.append(["released (catalog)", entry.get("released") or ""])
    meta.append(["download URL", entry["download_url"]])
    if direct:
        meta += [["source page", entry.get("source_page") or ""],
                 ["archive", f"`{entry['archive']}` ({entry['archive_bytes']:,} bytes, sha256 `{entry['archive_sha256']}`)"],
                 ["member loaded", f"`{entry['zip_member']}`"],
                 ["layout", "; ".join(f"{k}={v!r}" for k, v in entry["layout"].items() if v not in (None, False, 0, "csv")) or "plain CSV"]]
    meta += [
        ["file", f"`{entry['file']}`"],
        ["bytes", f"{entry['bytes']:,}"],
        ["sha256", f"`{entry['sha256']}`"],
        ["data rows", f"{prof['rows']:,}"],
        ["rows padded or truncated to the header width", str(prof["ragged"])],
        ["columns", str(len(prof["header"]))],
    ]
    if "program_fy" in entry:
        meta.append(["program fiscal year (from file name)", str(entry["program_fy"])])
    L += _table(["item", "value"], meta)
    L.append("")

    diff = header_diff(prof["header"], ds_cfg["expected_headers"])
    L.append(f"### Header ({len(prof['header'])} columns)")
    L.append("")
    if diff:
        L.append("Differs from `config/datasets.yml`:")
        L += [f"- {d}" for d in diff]
    else:
        L.append("Identical to `expected_headers` in `config/datasets.yml` (names and order).")
    L.append("")
    L.append("`" + "`, `".join(prof["header"]) + "`")
    L.append("")

    nk = ds_cfg.get("natural_key", [])
    L.append(f"### Natural key: {', '.join(f'`{k}`' for k in nk) or '(none configured)'}")
    L.append("")
    if prof["natural_key_present"]:
        if prof["duplicate_keys"]:
            L.append(f"**{prof['duplicate_keys']:,} duplicated key values** covering {prof['duplicate_extra_rows']:,} extra rows (R9: a test failure, not a DISTINCT).")
        else:
            L.append("Unique: 0 duplicated key values.")
    else:
        L.append("Natural key columns not all present in the file.")
    L.append("")

    cols = {c.name: c for c in prof["columns"]}
    ccn_col = FACILITY_ID if FACILITY_ID in cols else (HOSPITAL_CCN if HOSPITAL_CCN in cols else None)
    if ccn_col:
        c = cols[ccn_col]
        lengths = Counter()
        letters = leading_zero = 0
        for v, n in c.values.items():
            lengths[len(v)] += n
            if re.search(r"[A-Za-z]", v):
                letters += n
            if v.startswith("0"):
                leading_zero += n
        L.append(f"### `{ccn_col}` (CCN)")
        L.append("")
        L += _table(["length", "rows"], [[str(k), f"{v:,}"] for k, v in sorted(lengths.items())])
        L.append("")
        L.append(f"- rows whose CCN contains a letter: {letters:,}")
        L.append(f"- rows whose CCN starts with `0` (leading zero present): {leading_zero:,}")
        L.append(f"- distinct CCNs: {c.distinct:,}")
        if prof["cah_ccn_34"]:
            L.append(f"- critical access hospitals (`{HOSPITAL_TYPE}` contains 'Critical Access'): CCN characters 3-4 by value, national: "
                     + ", ".join(f"`{k}` {v:,}" for k, v in sorted(prof["cah_ccn_34"].items())))
            L.append(f"- same for {scope}: "
                     + (", ".join(f"`{k}` {v:,}" for k, v in sorted(prof["scope_cah_ccn_34"].items())) or "none"))
        L.append("")

    if STATE in cols:
        L.append(f"### Scope: `{STATE}` in {scope}")
        L.append("")
        L.append(f"- rows: {prof['scope_rows']:,} of {prof['rows']:,}")
        if FACILITY_ID in cols:
            L.append(f"- distinct `{FACILITY_ID}`: {prof['scope_facilities']:,}")
        L.append(f"- distinct `{STATE}` values in the file: {cols[STATE].distinct}")
        L.append("")
    elif prof.get("scope_by") == "ccn" and ccn_col:
        L.append(f"### Scope: `{ccn_col}` among the in-scope hospitals of the general-information file ({scope})")
        L.append("")
        L.append("The file has no State column; a row is in scope when its CCN belongs to an in-scope hospital in `hgi`.")
        L.append(f"- rows: {prof['scope_rows']:,} of {prof['rows']:,}")
        L.append(f"- distinct `{ccn_col}`: {prof['scope_facilities']:,}")
        L.append("")

    L.append("### Columns")
    L.append("")
    rows = []
    sentinels: Counter[str] = Counter()
    for i, c in enumerate(prof["columns"], 1):
        cls = c.classify()
        note = ""
        if cls == "numeric":
            nn = c.non_numeric()
            note = "; ".join(f"{_code(v)} {n:,}" for v, n in nn) or "none"
            for v, n in nn:
                sentinels[v] += n
        rows.append([str(i), f"`{c.name}`", cls, f"{c.nonempty:,}", f"{c.distinct:,}", str(c.max_len), note])
    L += _table(["#", "column", "class", "non-empty", "distinct", "max len", "non-numeric values (numeric columns)"], rows)
    L.append("")

    cats = [c for c in prof["columns"] if c.classify() in ("categorical", "numeric", "code") and 0 < c.distinct <= MAX_CATEGORICAL]
    if cats:
        L.append(f"### Categorical values (columns with at most {MAX_CATEGORICAL} distinct values)")
        L.append("")
        for c in cats:
            L.append(f"#### `{c.name}`")
            L.append("")
            ordered = sorted(c.values.items(), key=lambda vc: (-vc[1], vc[0]))
            L += _table(["value", "rows (national)", f"rows ({scope})"],
                        [[_code(v), f"{n:,}", f"{c.scope_values.get(v, 0):,}"] for v, n in ordered])
            L.append("")

    nums = [c for c in prof["columns"] if c.classify() == "numeric"]
    if nums:
        L.append("### Numeric columns")
        L.append("")
        rows = []
        for c in nums:
            vals = c.numeric_values()
            floats = sorted(vals, key=float)
            rows.append([f"`{c.name}`", f"{c.numeric_rows():,}", floats[0], floats[-1],
                         str(max(_decimals(v) for v in vals)),
                         "; ".join(f"{_code(v)} {n:,}" for v, n in c.non_numeric()) or "none"])
        L += _table(["column", "numeric rows", "min", "max", "max decimals", "non-numeric values"], rows)
        L.append("")

    dates = [c for c in prof["columns"] if c.classify() == "date"]
    if dates:
        L.append("### Date columns")
        L.append("")
        rows = []
        for c in dates:
            pats = ", ".join(f"{k} ({v:,})" for k, v in sorted(c.date_patterns().items()))
            vals = sorted(v for v in c.values if v != "")
            shown = ", ".join(f"`{v}`" for v in vals) if len(vals) <= MAX_DATE_LIST else f"{len(vals)} distinct, `{vals[0]}` to `{vals[-1]}` (lexical)"
            bad = [v for v in vals if not any(rx.match(v) for _, rx in DATE_PATTERNS)]
            rows.append([f"`{c.name}`", pats, shown, "; ".join(_code(v) for v in bad) or "none"])
        L += _table(["column", "patterns (rows)", "values", "unparsed values"], rows)
        L.append("")

    if prof["pair_counts"]:
        L.append("### Numeric presence across column pairs")
        L.append("")
        L.append("How often a value is numeric, empty or a sentinel in one column given the other (feeds the staging rules).")
        L.append("")
        for (a, b), counter in prof["pair_counts"].items():
            L.append(f"#### `{a}` vs `{b}`")
            L.append("")
            L += _table([f"`{a}`", f"`{b}`", "rows"],
                        [[sa, sb, f"{n:,}"] for (sa, sb), n in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))])
            L.append("")

    L.append("### Sentinel strings found in numeric columns")
    L.append("")
    if sentinels:
        L += _table(["string", "occurrences"], [[_code(v), f"{n:,}"] for v, n in sorted(sentinels.items(), key=lambda vc: (-vc[1], vc[0]))])
    else:
        L.append("None.")
    L.append("")
    return L


REJECT_REASONS = {
    "facility_id_missing": "Facility ID is blank after trimming.",
    "facility_id_too_long": "Facility ID is longer than six characters; R2 pads shorter values and never truncates.",
    "facility_id_invalid_chars": "Facility ID holds a character outside 0-9 and A-Z after padding (T2 shape).",
    "measure_id_missing": "Measure ID is empty.",
    "comparison_label_missing": "'Compared to National' is empty; every published row carries a label (R11).",
    "footnote_missing": "Footnote code is empty.",
    "footnote_too_long": "Footnote code is longer than five characters.",
    "footnote_text_missing": "Footnote text is empty.",
    "footnote_text_too_long": "Footnote text is longer than 400 characters.",
    "rating_out_of_range": "Overall rating converts to a number outside 1 to 5.",
    "facility_name_missing": "Facility Name is blank.",
    "state_invalid": "State is blank or not two characters.",
    "zip_invalid": "ZIP Code is not five digits after padding (a ZIP+4 keeps its first five digits; R8).",
    "hospital_type_missing": "Hospital Type is blank.",
    "emergency_services_unrecognised": "Emergency Services is neither Yes nor No (R10).",
    "birthing_flag_unrecognised": "Birthing-friendly designation is neither Y nor blank.",
    "measure_name_missing": "Measure Name is blank.",
    "measure_not_recognised": "Measure Name matches none of the six condition patterns (R6).",
    "program_fy_unparsed": "No FY_nnnn token in the source file name (§6.3).",
    "start_date_missing": "Start Date is blank.",
    "start_date_invalid": "Start Date does not parse as MM/DD/YYYY (R4).",
    "end_date_missing": "End Date is blank.",
    "end_date_invalid": "End Date does not parse as MM/DD/YYYY (R4).",
    "program_fy_unparsed": "No FY nnnn token in the source file name (§6.3).",
    "factor_missing": "Payment adjustment factor is blank; every hospital in the supplemental file carries one.",
    "factor_unparseable": "Payment adjustment factor is neither a number nor a known sentinel.",
    "reduction_pct_unparseable": "Payment reduction percentage is not a percentage string such as 0.04%.",
    "reduction_pct_disagrees": "Published payment reduction percentage differs from (1 - factor) x 100 by more than rounding.",
    "peer_group_invalid": "Peer group assignment is not 1 to 5.",
    "penalty_indicator_invalid": "A penalty indicator is neither Y nor N (one reason per condition, suffixed with the condition).",
}
UNPARSEABLE_NOTE = "Value is neither a number nor a known sentinel and holds no letters, so it could not be typed (R5)."
MAX_LISTED_REJECTS = 25


def _explain(reason: str) -> str:
    if reason.startswith("unparseable:"):
        return UNPARSEABLE_NOTE
    if reason.startswith("precision_exceeds:"):
        return "Value has more decimals than the typed column holds; refused rather than rounded silently."
    return REJECT_REASONS.get(reason, "(no description registered for this reason code)")


def staging_section(entries: dict, states: list[str]) -> list[str]:
    """Reject counts and suppression reasons from the database, so the profile explains what staging did.
    Written only from live tables; if the database or the tables are absent the section says so."""
    from hqbi import db

    L = ["## Staging results", ""]
    try:
        conn = db.connect()
    except Exception as exc:  # noqa: BLE001 - reported in the document instead of crashing
        first = str(exc).splitlines()[0][:160]
        L.append(f"Database not reachable when this profile was written ({first}). Run `make up`, `make load`, `make transform`, then `make profile`.")
        L.append("")
        return L
    scope = "/".join(states)
    with conn:
        cur = conn.cursor()
        for key, entry in entries.items():
            stg_table, fy_filter, rej_filter = stg_table_for(key), "", ""
            if stg_table in SHARED_STG_TABLES:     # several raw tables feed one stg table, split by program FY;
                fy_filter = f" WHERE program_fy = {int(entry['program_fy'])}"   # rejects by file, their FY may be unparsed
                rej_filter = " WHERE _source_file = N'" + Path(entry["file"]).name.replace("'", "''") + "'"
            cur.execute("SELECT OBJECT_ID(%s), OBJECT_ID(%s), OBJECT_ID(%s)", (f"raw.{key}", f"stg.{stg_table}", f"stg.reject_{stg_table}"))
            raw_id, stg_id, rej_id = cur.fetchone()
            L.append(f"### `{key}`" + (f" (staged into `stg.{stg_table}`, program FY {entry['program_fy']})" if fy_filter else ""))
            L.append("")
            if not (raw_id and stg_id and rej_id):
                L.append("Not loaded or not staged in the database yet (`make load`, `make transform`).")
                L.append("")
                continue
            cur.execute(f"SELECT (SELECT COUNT(*) FROM raw.[{key}]), (SELECT COUNT(*) FROM stg.[{stg_table}]{fy_filter}), (SELECT COUNT(*) FROM stg.[reject_{stg_table}]{rej_filter})")
            raw_n, stg_n, rej_n = cur.fetchone()
            L += _table(["layer", "rows"], [["raw", f"{raw_n:,}"], ["stg", f"{stg_n:,}"], ["rejects", f"{rej_n:,}"],
                                            ["raw - (stg + rejects)", f"{raw_n - stg_n - rej_n:,}"]])
            L.append("")
            cur.execute(f"SELECT LTRIM(RTRIM(value)) AS reason, COUNT(*) FROM stg.[reject_{stg_table}] "
                        f"CROSS APPLY STRING_SPLIT(reject_reason, ';'){rej_filter} GROUP BY LTRIM(RTRIM(value)) ORDER BY COUNT(*) DESC, 1")
            reasons = cur.fetchall()
            if reasons:
                L.append("Reject reasons (a row can carry several):")
                L.append("")
                L += _table(["reason", "rows", "meaning"], [[f"`{r}`", f"{n:,}", _explain(r)] for r, n in reasons])
                L.append("")
                if rej_n <= MAX_LISTED_REJECTS:
                    cur.execute(f"SELECT * FROM stg.[reject_{stg_table}]{rej_filter} ORDER BY _row_num")
                    names = [d[0] for d in cur.description]
                    L.append("Rejected rows:")
                    L.append("")
                    L += _table([n.replace("_raw", " (raw)").replace("_", " ") for n in names],
                                [[str(v) if n in ("_row_num", "reject_reason") else _code(v or "") for n, v in zip(names, row)] for row in cur.fetchall()])
                    L.append("")
            else:
                L.append("No rejected rows.")
                L.append("")
            rows = []
            for table in [stg_table] + STG_COMPANION_TABLES.get(stg_table, []):
                cur.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'stg' AND TABLE_NAME = %s "
                            "AND COLUMN_NAME LIKE '%%[_]reason' ORDER BY ORDINAL_POSITION", (table,))
                reason_cols = [r[0] for r in cur.fetchall()]
                cur.execute("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'stg' AND TABLE_NAME = %s AND COLUMN_NAME IN ('state', 'facility_id')", (table,))
                scope_cols = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'stg' AND TABLE_NAME = %s AND COLUMN_NAME = 'state'", (table,))
                has_state = cur.fetchone()[0] > 0
                state_list = ", ".join(repr(s) for s in states)
                for col in reason_cols:
                    from_sql = f"FROM stg.[{table}] AS t"
                    if has_state:
                        scope_sql = f"SUM(CASE WHEN t.state IN ({state_list}) THEN 1 ELSE 0 END)"
                    elif scope_cols:   # no State column: scope through the hospital file's CCNs (a join, not a subquery in the aggregate)
                        scope_sql = "SUM(CASE WHEN sc.facility_id IS NOT NULL THEN 1 ELSE 0 END)"
                        from_sql += f" LEFT JOIN (SELECT DISTINCT facility_id FROM stg.hgi WHERE state IN ({state_list})) AS sc ON sc.facility_id = t.facility_id"
                    else:
                        scope_sql = "NULL"
                    where = (fy_filter.replace(" WHERE ", " WHERE t.") + " AND" if fy_filter else " WHERE") + f" t.[{col}] IS NOT NULL"
                    cur.execute(f"SELECT t.[{col}], COUNT(*), {scope_sql} {from_sql}{where} GROUP BY t.[{col}] ORDER BY 1")
                    for reason, n, n_scope in cur.fetchall():
                        label = f"`{col}`" if table == stg_table else f"`{table}.{col}`"
                        rows.append([label, f"`{reason}`", f"{n:,}", "" if n_scope is None else f"{n_scope:,}"])
            if rows:
                L.append("Suppressed values (typed column is NULL, reason kept; R3):")
                L.append("")
                L += _table(["column", "reason", "rows (national)", f"rows ({scope})"], rows)
                L.append("")
            if key == "hgi":
                cur.execute("SELECT COUNT(*), SUM(CASE WHEN state IN (%s) THEN 1 ELSE 0 END) FROM stg.hgi WHERE ccn_type_agrees = 0" % ", ".join(repr(s) for s in states))
                n_dis, n_dis_scope = cur.fetchone()
                L.append(f"CCN type cross-check (§6.3, warn-level): {n_dis:,} hospitals nationally ({n_dis_scope or 0:,} in {scope}) where "
                         f"characters 3-4 of the CCN being `13` disagrees with the critical access hospital type.")
                if 0 < n_dis <= MAX_LISTED_REJECTS:
                    cur.execute("SELECT facility_id, state, hospital_type FROM stg.hgi WHERE ccn_type_agrees = 0 ORDER BY facility_id")
                    L.append("")
                    L += _table(["facility id", "state", "hospital type"], [[f"`{a}`", b, c] for a, b, c in cur.fetchall()])
                L.append("")
    return L


DW_REJECT_REASONS = {
    "hospital_not_in_dim": "The fact's CCN is not in the general-information file, so there is no dim_hospital row; no placeholder is created (§7).",
}
# raw dataset key -> stg table, where several raw tables (one per program FY) feed one stg table
FY_KEY_RE = re.compile(r"_fy\d{4}$")
SHARED_STG_TABLES = {"hrrp", "penalty"}   # one stg table fed by several raw tables, one per program FY (D55, D58)


def stg_table_for(key: str) -> str:
    """The stg table a raw key feeds: penalty_fy2027 -> penalty, hrrp_fy2025 -> hrrp, hcahps -> hcahps."""
    return FY_KEY_RE.sub("", key)


# stg table -> further stg tables built from the same rows, whose *_reason columns belong in the same section
STG_COMPANION_TABLES = {"penalty": ["penalty_measure"]}
# dw reject table -> (stg source table, the column that says whether the row reported a value, stg has a state column)
REJECT_FACT_SOURCES = {
    "reject_fact_hrrp": ("hrrp", "excess_readmission_ratio", True),
    "reject_fact_unplanned_visit": ("unplanned", "score", True),
    "reject_fact_hrrp_penalty": ("penalty", "payment_adjustment_factor", False),
    "reject_fact_hcahps": ("hcahps", "value", True),
    "reject_fact_mspb": ("mspb", "score", True),
}


def dw_section(states: list[str]) -> list[str]:
    """Row counts of the star schema and the fact rows rejected on the way, from the live database."""
    from hqbi import db

    L = ["## Star schema results", ""]
    try:
        conn = db.connect()
    except Exception as exc:  # noqa: BLE001 - reported in the document instead of crashing
        L.append(f"Database not reachable when this profile was written ({str(exc).splitlines()[0][:160]}).")
        L.append("")
        return L
    scope = "/".join(states)
    scope_sql = ", ".join(repr(s) for s in states)
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'dw' AND TABLE_TYPE = 'BASE TABLE' ORDER BY 1")
        tables = [r[0] for r in cur.fetchall()]
        if not tables:
            L.append("Schema `dw` is not built yet (`make transform`).")
            L.append("")
            return L
        rows = []
        for t in tables:
            cur.execute(f"SELECT COUNT(*) FROM dw.[{t}]")
            n = cur.fetchone()[0]
            in_scope = ""
            if t == "dim_hospital":
                cur.execute(f"SELECT COUNT(*) FROM dw.dim_hospital WHERE state IN ({scope_sql})")
                in_scope = f"{cur.fetchone()[0]:,}"
            elif t.startswith("fact_"):
                cur.execute(f"SELECT COUNT(*) FROM dw.[{t}] f JOIN dw.dim_hospital h ON h.hospital_key = f.hospital_key WHERE h.state IN ({scope_sql})")
                in_scope = f"{cur.fetchone()[0]:,}"
            rows.append([f"`dw.{t}`", f"{n:,}", in_scope])
        L += _table(["table", "rows (national)", f"rows ({scope})"], rows)
        L.append("")
        if "dim_hospital" in tables:
            cur.execute(f"SELECT system_mapping_source, COUNT(*), SUM(CASE WHEN state IN ({scope_sql}) THEN 1 ELSE 0 END) "
                        "FROM dw.dim_hospital GROUP BY system_mapping_source ORDER BY 1")
            L.append("Health-system mapping source on `dim_hospital` (§6.4; `none` means `Unreviewed` until H2):")
            L.append("")
            L += _table(["mapping_source", "hospitals (national)", f"hospitals ({scope})"], [[f"`{a}`", f"{b:,}", f"{c or 0:,}"] for a, b, c in cur.fetchall()])
            L.append("")
        for t in [t for t in tables if t.startswith("reject_fact_")]:
            fact = t[len("reject_"):]
            if t not in REJECT_FACT_SOURCES:
                L.append(f"`dw.{t}`: no source mapping registered in profile.py (REJECT_FACT_SOURCES); counts only.")
                cur.execute(f"SELECT COUNT(*) FROM dw.[{t}]")
                L.append(f"Rows: {cur.fetchone()[0]:,}")
                L.append("")
                continue
            stg_key, value_col, has_state = REJECT_FACT_SOURCES[t]
            cur.execute(f"SELECT reject_reason, COUNT(*), COUNT(DISTINCT facility_id) FROM dw.[{t}] GROUP BY reject_reason ORDER BY 2 DESC")
            reasons = cur.fetchall()
            L.append(f"Rows of `stg.{stg_key}` not in `dw.{fact}` (`dw.{t}`):")
            L.append("")
            if not reasons:
                L.append("None.")
                L.append("")
                continue
            L += _table(["reason", "rows", "hospitals", "meaning"], [[f"`{r}`", f"{n:,}", f"{h:,}", DW_REJECT_REASONS.get(r, "")] for r, n, h in reasons])
            L.append("")
            if not has_state:
                cur.execute(f"SELECT r.facility_id, COUNT(*) FROM dw.[{t}] r GROUP BY r.facility_id ORDER BY 1")
                L.append("The source carries no State column; `mart.vw_coverage` places such a CCN in a state through the HRRP or "
                         "unplanned-visit file where one carries it (D50). CCNs absent from the hospital file:")
                L.append("")
                L += _table(["facility id", "rows"], [[f"`{a}`", f"{b:,}"] for a, b in cur.fetchall()][:MAX_LISTED_REJECTS])
                L.append("")
                continue
            # a shared stg table holds several program FYs whose _row_num ranges overlap, so the FY is part of the join
            join_cols = "s._row_num = r._row_num" + (" AND s.program_fy = r.program_fy" if stg_key in SHARED_STG_TABLES else "")
            cur.execute(f"SELECT s.state, COUNT(DISTINCT s.facility_id), COUNT(*) FROM dw.[{t}] r JOIN stg.[{stg_key}] s ON {join_cols} "
                        "GROUP BY s.state ORDER BY 2 DESC, 1")
            by_state = cur.fetchall()
            L.append("By state (the state is the one the measure file carries):")
            L.append("")
            L += _table(["state", "hospitals", "rows"], [[a, f"{b:,}", f"{c:,}"] for a, b, c in by_state])
            L.append("")
            cur.execute(f"SELECT s.facility_id, MIN(s.facility_name), COUNT(*), SUM(CASE WHEN s.[{value_col}] IS NOT NULL THEN 1 ELSE 0 END) "
                        f"FROM dw.[{t}] r JOIN stg.[{stg_key}] s ON {join_cols} WHERE s.state IN ({scope_sql}) GROUP BY s.facility_id ORDER BY 1")
            in_scope_rej = cur.fetchall()
            L.append(f"In {scope}:")
            L.append("")
            if in_scope_rej:
                L += _table(["facility id", "name (as in the measure file)", "rows", "rows with a ratio"], [[f"`{a}`", _cell(b), f"{c:,}", f"{d:,}"] for a, b, c, d in in_scope_rej])
            else:
                L.append("None.")
            L.append("")
    return L


def penalty_recompute_section(states: list[str]) -> list[str]:
    """M12 on every hospital x program FY of the payment file (BUILD_SPEC_ADDENDUM 10.1): the reduction recomputed
    from the per-condition inputs against the published one, nationally and in scope, read from
    mart.penalty_recompute so the numbers here are the view's own."""
    from hqbi import db

    L = ["## Penalty recomputed from its per-condition inputs (M12)", ""]
    try:
        conn = db.connect()
    except Exception as exc:  # noqa: BLE001 - reported in the document instead of crashing
        L.append(f"Database not reachable when this profile was written ({str(exc).splitlines()[0][:160]}).")
        L.append("")
        return L
    scope = "/".join(states)
    scope_sql = ", ".join(repr(s) for s in states)
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT OBJECT_ID('mart.penalty_recompute')")
        if cur.fetchone()[0] is None:
            L.append("View `mart.penalty_recompute` is not built yet (`make transform`).")
            L.append("")
            return L
        cur.execute("SELECT penalty_recompute_tolerance_pct FROM mart.scope_settings")
        tol = cur.fetchone()[0]
        L.append(f"Every row of `dw.fact_hrrp_penalty`, recomputed by `mart.penalty_recompute` (the definition behind "
                 f"`vw_penalty`, F22 and T18): sum of the six M12 contributions, capped at 3, against the published "
                 f"`penalty_pct`. 'Within tolerance' = |residual| ≤ `settings.penalty_recompute_tolerance_pct` = {tol}; "
                 "'not recomputable' = an indicator row with a withheld input (D69). The published factor is the "
                 "reported value; this is the check beside it.")
        L.append("")
        cur.execute(f"""
            SELECT r.program_fy, CASE WHEN h.state IN ({scope_sql}) THEN 'in scope' ELSE 'other states' END AS part,
                   COUNT(*), SUM(CASE WHEN r.recompute_matches = 1 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN r.recompute_matches = 0 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN r.recompute_matches IS NULL THEN 1 ELSE 0 END),
                   MAX(ABS(r.recompute_residual_pct)), SUM(CAST(r.cap_binds_flag AS INT)), SUM(CAST(f.at_cap_flag AS INT)),
                   SUM(CASE WHEN r.conditions_contributing = 0 THEN 1 ELSE 0 END)
            FROM mart.penalty_recompute r
            JOIN dw.fact_hrrp_penalty f ON f.hospital_key = r.hospital_key AND f.program_fy = r.program_fy
            JOIN dw.dim_hospital h ON h.hospital_key = r.hospital_key
            GROUP BY r.program_fy, CASE WHEN h.state IN ({scope_sql}) THEN 'in scope' ELSE 'other states' END
            ORDER BY 1, 2""")
        rows = [[str(fy), part if part != "in scope" else f"in scope ({scope})", f"{n:,}", f"{ok:,}", f"{bad:,}", f"{na:,}",
                 "" if mx is None else f"{mx:.4f}", f"{cb:,}", f"{ac:,}", f"{zero:,}"]
                for fy, part, n, ok, bad, na, mx, cb, ac, zero in cur.fetchall()]
        L += _table(["program FY", "rows", "hospital-years", "within tolerance", "outside tolerance", "not recomputable",
                     "largest abs residual (points)", "cap binds", "at cap (published)", "no contribution"], rows)
        L.append("")
        cur.execute("""
            SELECT r.program_fy, h.state, h.facility_id, f.penalty_pct, r.penalty_recomputed_pct, r.recompute_residual_pct
            FROM mart.penalty_recompute r
            JOIN dw.fact_hrrp_penalty f ON f.hospital_key = r.hospital_key AND f.program_fy = r.program_fy
            JOIN dw.dim_hospital h ON h.hospital_key = r.hospital_key
            WHERE r.recompute_matches = 0 ORDER BY ABS(r.recompute_residual_pct) DESC, 1, 2, 3""")
        outside = cur.fetchall()
        L.append("Hospital-years outside the tolerance (a class to log in `docs/DEVIATIONS.md` if any appear):")
        L.append("")
        if outside:
            L += _table(["program FY", "state", "facility id", "published %", "recomputed %", "residual"],
                        [[str(a), b, f"`{c}`", f"{d}", f"{e:.4f}", f"{g:+.4f}"] for a, b, c, d, e, g in outside][:MAX_LISTED_REJECTS])
        else:
            L.append("None.")
        L.append("")
        cur.execute("""
            SELECT pm.program_fy, h.state, h.facility_id, m.condition_code,
                   CASE WHEN pm.drg_payment_ratio IS NULL THEN CONCAT('drg_payment_ratio: ', pm.drg_payment_ratio_reason)
                        WHEN pm.err IS NULL THEN CONCAT('err: ', pm.err_reason)
                        ELSE 'peer_group_median_err' END
            FROM dw.fact_hrrp_penalty_measure pm
            JOIN dw.dim_hospital h ON h.hospital_key = pm.hospital_key
            JOIN dw.dim_measure m ON m.measure_key = pm.measure_key
            WHERE pm.penalty_indicator = 1 AND (pm.drg_payment_ratio IS NULL OR pm.excess_vs_peer_median IS NULL)
            ORDER BY 1, 2, 3, 4""")
        withheld = cur.fetchall()
        L.append("Indicator rows (CMS's Y) with a withheld input, which leave their hospital-year not recomputable (D69):")
        L.append("")
        if withheld:
            L += _table(["program FY", "state", "facility id", "condition", "withheld input"],
                        [[str(a), b, f"`{c}`", d, f"`{e}`"] for a, b, c, d, e in withheld][:MAX_LISTED_REJECTS])
        else:
            L.append("None.")
        L.append("")
        cur.execute("""
            SELECT r.program_fy, COUNT(*) FROM mart.penalty_recompute r
            JOIN dw.fact_hrrp_penalty f ON f.hospital_key = r.hospital_key AND f.program_fy = r.program_fy
            WHERE CASE WHEN r.cap_binds_flag = 1 THEN 1 ELSE 0 END <> CASE WHEN f.at_cap_flag = 1 THEN 1 ELSE 0 END GROUP BY r.program_fy ORDER BY 1""")
        disagree = cur.fetchall()
        L.append("Hospital-years where the recomputed cap (uncapped sum above 3) and the published cap flag (factor 0.97) disagree: "
                 + ("none." if not disagree else ", ".join(f"FY {fy}: {n:,}" for fy, n in disagree)))
        L.append("")
    return L


def write_profile() -> Path:
    manifest = load_manifest()
    cfg = datasets_config()
    st = settings()
    states = [s.strip() for s in st["states"]]
    scope = "/".join(states)
    entries = manifest.get("datasets", {})
    if not entries:
        raise SystemExit("data/manifest.json has no datasets; run `make ingest` first")

    out: list[str] = []
    out.append("# Data profile")
    out.append("")
    out.append("Generated by `make profile` from the raw files listed in `data/manifest.json`. Do not edit by hand: "
               "every number below comes from one pass over the named file, read as strings "
               "(`dtype=str`, `keep_default_na=False` semantics). Re-run after `make ingest`.")
    out.append("")
    summary_rows = []
    sections: list[str] = []
    scope_ccns = scope_ccns_from_hgi(entries, states)
    for key, entry in entries.items():
        ds_cfg = cfg["datasets"].get(key)
        if ds_cfg is None:
            print(f"WARNING {key}: in data/manifest.json but not in config/datasets.yml; skipped", file=sys.stderr)
            continue
        path = REPO_ROOT / entry["file"]
        if not path.exists():
            raise SystemExit(f"{key}: {entry['file']} is missing; run `make ingest`")
        prof = profile_file(path, ds_cfg.get("natural_key", []), states, ds_cfg.get("profile_pairs"),
                            layout=entry.get("layout"), scope_ccns=scope_ccns)
        diff = header_diff(prof["header"], ds_cfg["expected_headers"])
        summary_rows.append([f"`{key}`", entry["title"], entry["id"], entry["modified"],
                             str(entry.get("program_fy", "")), f"{prof['rows']:,}", str(len(prof["header"])),
                             "matches" if not diff else "DIFFERS", f"{prof['scope_rows']:,}", f"{prof['scope_facilities']:,}"])
        sections += render_dataset(key, entry, ds_cfg, prof, states)
    out.append("## Summary")
    out.append("")
    out += _table(["key", "dataset", "id", "modified", "program FY", "rows", "columns", "header vs config",
                   f"{scope} rows", f"{scope} facilities"], summary_rows)
    out.append("")
    out += sections
    out += staging_section({k: v for k, v in entries.items() if k in cfg["datasets"]}, states)
    out += dw_section(states)
    out += penalty_recompute_section(states)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    dest = DOCS_DIR / "DATA_PROFILE.md"
    dest.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    print(f"wrote {dest.relative_to(REPO_ROOT)} ({len(entries)} datasets)")
    return dest
