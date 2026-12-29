"""Build data/seed/health_system_map.csv (BUILD_SPEC §6.4).

Order: in-scope hospitals from stg.hgi -> join the AHRQ Compendium hospital linkage file on CCN
(mapping_source ahrq_2023) -> unmatched hospitals become 'Unreviewed' (mapping_source none) ->
data/seed/health_system_overrides.csv wins last. The file is sorted by facility_id so it only
changes when the inputs do. The list of 'Unreviewed' hospitals is printed for the owner (H2).

The map is a committed, reviewed artefact, so the command protects it: it refuses to run against a
fixtures load (HQBI_SOURCE=fixtures stages a slice of the hospitals), refuses to replace AHRQ matches
with 'Unreviewed' when the linkage file has gone missing (unless --force), reports every row it would
add, remove or change, and with --check writes nothing and exits 1 when the file would change.

The AHRQ site cannot be fetched by the build (DEVIATIONS D11); the owner saves the linkage file
under settings.ahrq_linkage_dir. When no file is there the map is still written, with every
hospital 'Unreviewed', and a warning says so (D28).
"""

from __future__ import annotations

import csv
import shutil
import re
import sys
from pathlib import Path

from hqbi import db
from hqbi.config import REPO_ROOT, SEED_DIR, datasets_config, settings

MAP_HEADERS = ["facility_id", "facility_name", "health_system_name", "mapping_source", "source_url", "verified_date", "note"]
UNREVIEWED = "Unreviewed"
INDEPENDENT = "Independent"
SOURCE_AHRQ = "ahrq_2023"
SOURCE_NONE = "none"
SOURCE_OWNER = "owner_review"          # a human confirmed the row (H2); the only source allowed to say 'Independent'
SOURCE_HEURISTIC = "name_heuristic"    # guessed from the hospital's name; marked for review (§6.4)
ALLOWED_SOURCES = {SOURCE_AHRQ, SOURCE_NONE, SOURCE_OWNER, SOURCE_HEURISTIC}
OVERRIDE_SOURCES = {SOURCE_OWNER, SOURCE_HEURISTIC}
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# AHRQ column names seen or expected (lower case, spaces and hyphens as underscores). Fails loudly otherwise.
CCN_COLUMNS = ("ccn", "hospital_ccn", "ccn_number", "medicare_ccn", "provider_id", "medicare_provider_number")
SYS_ID_COLUMNS = ("health_sys_id", "health_system_id", "hsid", "sys_id")
SYS_NAME_COLUMNS = ("health_sys_name", "health_system_name", "system_name", "sys_name")


def _rel(path: Path) -> Path:
    """Repo-relative for messages when the path is inside the repo, otherwise unchanged."""
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        return path


def normalise_ccn(value: str) -> str:
    """Mirror staging rule R2 for ids from hand-maintained or third-party files: trim, upper-case, drop a
    spreadsheet '.0', pad to six characters with leading zeros. Longer values are returned as they are and
    will fail to match (the caller reports them)."""
    v = str(value or "").strip().upper()
    if v.endswith(".0") and v[:-2].isdigit():
        v = v[:-2]
    return v.zfill(6) if 0 < len(v) < 6 else v


def _find_linkage_file(directory: Path) -> Path | None:
    if not directory.exists():
        return None
    files = [p for p in directory.iterdir() if p.suffix.lower() in (".csv", ".xlsx")]
    candidates = sorted(p for p in files if "linkage" in p.name.lower()) or sorted(files)
    return candidates[0] if candidates else None


def _column_key(name: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower())


def _pick(columns, options: tuple[str, ...]) -> str | None:
    keys = {_column_key(c): c for c in columns}
    for o in options:
        if o in keys:
            return keys[o]
    return None


def read_ahrq_linkage(path: Path) -> dict[str, tuple[str, str]]:
    """CCN -> (system id, system name) from the AHRQ hospital linkage file (CSV, or the workbook sheet that
    carries a CCN column). A CCN listed twice keeps the row with a system name; two different names warn."""
    import pandas as pd

    if path.suffix.lower() == ".csv":
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding_errors="replace")
    else:
        sheets = pd.read_excel(path, dtype=str, sheet_name=None)
        frame = next((f.fillna("") for f in sheets.values() if _pick(f.columns, CCN_COLUMNS)), None)
        if frame is None:
            raise SystemExit(f"{path.name}: no sheet has a CCN column among {CCN_COLUMNS}; update hqbi.seedmap")
    ccn_col, id_col, name_col = _pick(frame.columns, CCN_COLUMNS), _pick(frame.columns, SYS_ID_COLUMNS), _pick(frame.columns, SYS_NAME_COLUMNS)
    missing = [what for what, col in (("CCN", ccn_col), ("system id", id_col), ("system name", name_col)) if col is None]
    if missing:
        raise SystemExit(f"{path.name}: no {', '.join(missing)} column among {list(frame.columns)}; update the *_COLUMNS tuples in hqbi.seedmap")
    out: dict[str, tuple[str, str]] = {}
    for ccn, sid, sname in zip(frame[ccn_col], frame[id_col], frame[name_col]):
        ccn = normalise_ccn(ccn)
        if not ccn:
            continue
        entry = (str(sid).strip(), str(sname).strip())
        if ccn in out:
            kept = out[ccn]
            if kept[1] and entry[1] and kept[1] != entry[1]:
                print(f"WARNING AHRQ: CCN {ccn} appears with two different systems ({kept[1]!r}, {entry[1]!r}); first kept", file=sys.stderr)
                continue
            if kept[1] or not entry[1]:
                continue
        out[ccn] = entry
    return out


def read_csv_rows(path: Path, headers: list[str]) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != headers:
            raise SystemExit(f"{_rel(path)}: header {reader.fieldnames} differs from {headers}")
        rows = []
        for i, row in enumerate(reader, start=2):
            if None in row or any(v is None for v in row.values()):
                raise SystemExit(f"{_rel(path)} line {i}: {len([v for v in row.values() if v is not None])} fields, expected {len(headers)}")
            rows.append({k: (v or "").strip() for k, v in row.items()})
        return rows


def validate_overrides(rows: list[dict[str, str]], path: Path, lines: list[int] | None = None) -> dict[str, dict[str, str]]:
    """Hand-maintained rows must be unambiguous: one row per hospital, a known mapping_source, an ISO date
    for human-confirmed rows, and 'Independent' only from a human (§6.4). `lines` gives each row's line in the
    file when the rows are a filtered subset (the worksheet); otherwise rows are numbered from line 2."""
    where = _rel(path)
    out: dict[str, dict[str, str]] = {}
    for idx, r in enumerate(rows):
        i = lines[idx] if lines else idx + 2
        fid = normalise_ccn(r["facility_id"])
        if len(fid) != 6:
            raise SystemExit(f"{where} line {i}: facility_id {r['facility_id']!r} is not a six-character CCN")
        if fid in out:
            raise SystemExit(f"{where} line {i}: facility_id {fid} appears twice")
        if not r["health_system_name"] or r["health_system_name"] == UNREVIEWED:
            raise SystemExit(f"{where} line {i}: {fid} needs a health_system_name other than '{UNREVIEWED}'")
        if r["mapping_source"] not in OVERRIDE_SOURCES:
            raise SystemExit(f"{where} line {i}: {fid} mapping_source {r['mapping_source']!r} must be one of {sorted(OVERRIDE_SOURCES)}")
        if r["health_system_name"] == INDEPENDENT and r["mapping_source"] != SOURCE_OWNER:
            raise SystemExit(f"{where} line {i}: {fid} '{INDEPENDENT}' needs mapping_source {SOURCE_OWNER} (a human confirms it)")
        if r["verified_date"] and not ISO_DATE.match(r["verified_date"]):
            raise SystemExit(f"{where} line {i}: {fid} verified_date {r['verified_date']!r} is not YYYY-MM-DD")
        if r["mapping_source"] == SOURCE_OWNER and not r["verified_date"]:
            raise SystemExit(f"{where} line {i}: {fid} {SOURCE_OWNER} rows need a verified_date")
        r = dict(r)
        r["facility_id"] = fid
        out[fid] = r
    return out


def in_scope_hospitals(states: list[str]) -> list[tuple[str, str, str]]:
    with db.connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT OBJECT_ID('stg.hgi')")
        if cur.fetchone()[0] is None:
            raise SystemExit("stg.hgi does not exist; run `make load` and `make transform` first")
        placeholders = ", ".join(["%s"] * len(states))
        cur.execute(f"SELECT facility_id, facility_name, city FROM stg.hgi WHERE state IN ({placeholders}) ORDER BY facility_id", tuple(states))
        return [(r[0], r[1], r[2]) for r in cur.fetchall()]


def diff_rows(old: list[dict[str, str]], new: list[dict[str, str]]) -> list[str]:
    """Human-readable differences by facility_id (added, removed, changed), empty when identical."""
    o = {r["facility_id"]: r for r in old}
    n = {r["facility_id"]: r for r in new}
    out = []
    for fid in sorted(set(o) | set(n)):
        if fid not in o:
            out.append(f"  + {fid}  {n[fid]['health_system_name']} ({n[fid]['mapping_source']})")
        elif fid not in n:
            out.append(f"  - {fid}  {o[fid]['health_system_name']} ({o[fid]['mapping_source']})")
        elif o[fid] != n[fid]:
            changed = ", ".join(f"{k}: {o[fid][k]!r} -> {n[fid][k]!r}" for k in MAP_HEADERS if o[fid][k] != n[fid][k])
            out.append(f"  ~ {fid}  {changed}")
    return out


def build_seed_map(write: bool = True, force: bool = False) -> tuple[list[dict[str, str]], bool]:
    """Returns (rows, changed). Writes the map only when `write` is set and the content differs."""
    from hqbi.land import source_name

    st = settings()
    cfg = datasets_config()
    states = [s.strip() for s in st["states"]]
    map_path = REPO_ROOT / cfg["seeds"]["health_system_map"]["file"]
    overrides_path = REPO_ROOT / cfg["seeds"]["health_system_overrides"]["file"]
    linkage_dir = REPO_ROOT / st.get("ahrq_linkage_dir", "data/raw/ahrq/2023")
    source_url = st.get("ahrq_source_url", "")

    if source_name() != "raw":
        raise SystemExit(f"HQBI_SOURCE={source_name()}: the seed map is built from the full general-information file; "
                         "load with HQBI_SOURCE unset (or =raw), run `make transform`, then `make seedmap`")
    existing = read_csv_rows(map_path, MAP_HEADERS)
    hospitals = in_scope_hospitals(states)
    linkage_file = _find_linkage_file(linkage_dir)
    linkage: dict[str, tuple[str, str]] = {}
    if linkage_file is None:
        ahrq_rows = sum(1 for r in existing if r["mapping_source"] == SOURCE_AHRQ)
        if ahrq_rows and not force:
            raise SystemExit(f"no AHRQ linkage file under {_rel(linkage_dir)} but {_rel(map_path)} holds "
                             f"{ahrq_rows} {SOURCE_AHRQ} rows; restore the file (DEVIATIONS D11) or pass --force to replace them with '{UNREVIEWED}'")
        print(f"WARNING: no AHRQ linkage file under {_rel(linkage_dir)}; every hospital is '{UNREVIEWED}' "
              f"until the owner saves the file there (DEVIATIONS D11) and reruns `make seedmap`", file=sys.stderr)
    else:
        linkage = read_ahrq_linkage(linkage_file)
        print(f"AHRQ linkage file: {_rel(linkage_file)} ({len(linkage):,} CCNs)")
    if existing and len(existing) != len(hospitals):
        print(f"WARNING: {len(hospitals)} in-scope hospitals in stg.hgi but {len(existing)} rows in the existing map; "
              "the general-information file has changed, review the added and removed rows below", file=sys.stderr)

    rows: list[dict[str, str]] = []
    for fid, name, _city in hospitals:
        hit = linkage.get(fid)
        if hit and hit[1]:
            rows.append({"facility_id": fid, "facility_name": name, "health_system_name": hit[1], "mapping_source": SOURCE_AHRQ,
                         "source_url": source_url, "verified_date": "", "note": f"AHRQ health_sys_id {hit[0]}" if hit[0] else ""})
        else:
            note = "AHRQ file not available" if not linkage else ("in AHRQ file, no system listed" if hit else "no AHRQ 2023 match")
            rows.append({"facility_id": fid, "facility_name": name, "health_system_name": UNREVIEWED, "mapping_source": SOURCE_NONE,
                         "source_url": "", "verified_date": "", "note": note})

    overrides = validate_overrides(read_csv_rows(overrides_path, MAP_HEADERS), overrides_path)
    by_id = {r["facility_id"]: r for r in rows}
    unmatched = sorted(fid for fid in overrides if fid not in by_id)
    if unmatched:
        raise SystemExit(f"{_rel(overrides_path)}: no in-scope hospital in stg.hgi for facility_id {', '.join(unmatched)}; "
                         "an H2 decision must not be lost silently, fix the id or remove the row")
    for fid, ov in overrides.items():
        merged = dict(ov)
        merged["facility_name"] = merged["facility_name"] or by_id[fid]["facility_name"]
        by_id[fid] = merged
    rows = [by_id[k] for k in sorted(by_id)]

    unreviewed = [r for r in rows if r["health_system_name"] == UNREVIEWED]
    by_source: dict[str, int] = {}
    for r in rows:
        by_source[r["mapping_source"]] = by_source.get(r["mapping_source"], 0) + 1
    print(f"in-scope hospitals: {len(rows):,}; by mapping_source: " + ", ".join(f"{k} {v}" for k, v in sorted(by_source.items()))
          + f"; overrides applied: {len(overrides)}")
    if unreviewed:
        print(f"\n{len(unreviewed)} hospital(s) still '{UNREVIEWED}' (H2: review and record each in {_rel(overrides_path)}):")
        for r in unreviewed:
            print(f"  {r['facility_id']}  {r['facility_name']}")

    changes = diff_rows(existing, rows)
    changed = bool(changes) or not map_path.exists()
    if changes:
        print(f"\n{len(changes)} row(s) differ from {_rel(map_path)}:")
        print("\n".join(changes))
    elif existing:
        print(f"\n{_rel(map_path)} is up to date")

    if write and changed:
        SEED_DIR.mkdir(parents=True, exist_ok=True)
        with map_path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=MAP_HEADERS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"\nwrote {_rel(map_path)} ({len(rows)} rows); rerun `make load` and `make transform` to rebuild dw")
    elif changed:
        print("\n--check: nothing written")
    if write and not overrides_path.exists():
        with overrides_path.open("w", encoding="utf-8", newline="") as fh:
            csv.DictWriter(fh, fieldnames=MAP_HEADERS, lineterminator="\n").writeheader()
    return rows, changed


# ---------------------------------------------------------------------------------------------------------------
# H2 review worksheet (BUILD_SPEC_ADDENDUM Phase 9). The worksheet is the owner's working file for the health-system
# review: one row per in-scope hospital with what the map says today, what the AHRQ file says (when present), a
# name-group hint computed from the hospital names, and the decision columns the owner fills. It lives under
# private/ (gitignored, C8). --apply-worksheet turns filled decisions into override rows and rebuilds the map; the
# hint is for the reviewer and is never written anywhere but the worksheet (C2).
# ---------------------------------------------------------------------------------------------------------------

WORKSHEET_HEADERS = ["facility_id", "facility_name", "city", "current_system", "current_source", "ahrq_system", "name_group_hint",
                     "decision_system", "decision_source", "source_url", "verified_date", "note"]
DECISION_COLUMNS = ("decision_system", "decision_source", "source_url", "verified_date", "note")
GENERIC_WORDS = frozenset({"ST", "SAINT", "THE", "HOSPITAL", "MEMORIAL", "COMMUNITY", "MEDICAL", "CENTER"})
DEFAULT_WORKSHEET = REPO_ROOT / "private" / "H2_REVIEW.csv"


def name_words(name: str) -> list[str]:
    return [w for w in re.split(r"[^A-Z0-9]+", str(name or "").upper()) if w]


def name_group_hints(names: list[str]) -> dict[str, str]:
    """Name -> the longest leading run of words that two or more of the names share, or '' when there is none.
    A run made only of generic words (ST, SAINT, THE, HOSPITAL, MEMORIAL, COMMUNITY, MEDICAL, CENTER) is not a
    hint. Computed from the names given, nothing else: no list of organizations is stored (C2)."""
    words = {n: name_words(n) for n in names}
    counts: dict[tuple[str, ...], int] = {}
    for ws in words.values():
        for k in range(1, len(ws) + 1):
            counts[tuple(ws[:k])] = counts.get(tuple(ws[:k]), 0) + 1
    out: dict[str, str] = {}
    for n, ws in words.items():
        hint = ""
        for k in range(len(ws), 0, -1):
            run = tuple(ws[:k])
            if counts.get(run, 0) >= 2 and not all(w in GENERIC_WORDS for w in run):
                hint = " ".join(run)
                break
        out[n] = hint
    return out


def read_worksheet(path: Path) -> list[dict[str, str]]:
    return read_csv_rows(path, WORKSHEET_HEADERS)


def worksheet_rows(hospitals: list[tuple[str, str, str]], current: dict[str, dict[str, str]], linkage: dict[str, tuple[str, str]],
                   existing: list[dict[str, str]] | None = None) -> tuple[list[dict[str, str]], list[str]]:
    """One row per in-scope hospital, sorted by facility_id. Decision columns are carried over from an existing
    worksheet wherever they are filled. Returns (rows, ids of existing rows that are no longer in scope)."""
    hints = name_group_hints([name for _fid, name, _city in hospitals])
    kept = {normalise_ccn(r["facility_id"]): r for r in (existing or [])}
    rows = []
    for fid, name, city in sorted(hospitals, key=lambda h: h[0]):
        cur = current.get(fid, {})
        hit = linkage.get(fid)
        row = {
            "facility_id": fid, "facility_name": name, "city": city,
            "current_system": cur.get("health_system_name", UNREVIEWED), "current_source": cur.get("mapping_source", SOURCE_NONE),
            "ahrq_system": hit[1] if hit else "", "name_group_hint": hints.get(name, ""),
        }
        old = kept.get(fid, {})
        for c in DECISION_COLUMNS:
            row[c] = old.get(c, "")
        rows.append(row)
    orphans = sorted(set(kept) - {fid for fid, _n, _c in hospitals})
    return rows, orphans


def write_worksheet(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=WORKSHEET_HEADERS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def build_worksheet(path: Path = DEFAULT_WORKSHEET) -> list[dict[str, str]]:
    """`hqbi seedmap --worksheet`: write (or merge into) the owner's H2 review worksheet. Needs a full load."""
    from hqbi.land import source_name

    if source_name() != "raw":
        raise SystemExit(f"HQBI_SOURCE={source_name()}: the worksheet lists every in-scope hospital of the full general-information file; "
                         "load with HQBI_SOURCE unset (or =raw), run `make transform`, then `make worksheet`")
    st = settings()
    cfg = datasets_config()
    states = [s.strip() for s in st["states"]]
    map_path = REPO_ROOT / cfg["seeds"]["health_system_map"]["file"]
    linkage_dir = REPO_ROOT / st.get("ahrq_linkage_dir", "data/raw/ahrq/2023")
    current = {r["facility_id"]: r for r in read_csv_rows(map_path, MAP_HEADERS)}
    hospitals = in_scope_hospitals(states)
    linkage_file = _find_linkage_file(linkage_dir)
    linkage = read_ahrq_linkage(linkage_file) if linkage_file else {}
    return write_merged_worksheet(path, hospitals, current, linkage,
                                  ahrq_note="filled" if linkage else f"blank (no linkage file under {_rel(linkage_dir)}, D11)")


def write_merged_worksheet(path: Path, hospitals: list[tuple[str, str, str]], current: dict[str, dict[str, str]],
                           linkage: dict[str, tuple[str, str]], ahrq_note: str = "") -> list[dict[str, str]]:
    """The file half of `build_worksheet`, with no database: merge into an existing worksheet and write it. A row
    that has left the scope is dropped from the new file; when it carried a decision, the previous file is kept
    beside it as `<name>.bak` and the dropped values are printed, so checked work is never lost silently."""
    existing = read_worksheet(path) if path.exists() else []
    rows, orphans = worksheet_rows(hospitals, current, linkage, existing)
    kept = {normalise_ccn(r["facility_id"]): r for r in existing}
    lost = [kept[o] for o in orphans if any(kept[o][c] for c in DECISION_COLUMNS)]
    if lost:
        backup = path.with_name(path.name + ".bak")
        shutil.copyfile(path, backup)
        print(f"WARNING: {len(lost)} worksheet row(s) with a decision are not in scope any more and are not in the new file; "
              f"the previous file is kept as {_rel(backup)}:", file=sys.stderr)
        for r in lost:
            print("  " + ", ".join(f"{c}={r[c]}" for c in ("facility_id", *DECISION_COLUMNS) if r[c]), file=sys.stderr)
    write_worksheet(path, rows)
    decided = sum(1 for r in rows if r["decision_system"])
    hinted = sum(1 for r in rows if r["name_group_hint"])
    print(f"wrote {_rel(path)}: {len(rows)} in-scope hospitals, {decided} with a decision, {hinted} with a name-group hint"
          + (f", AHRQ systems {ahrq_note}" if ahrq_note else ""))
    dropped = len(orphans) - len(lost)
    if dropped:
        print(f"{dropped} undecided worksheet row(s) no longer in scope were dropped: {', '.join(o for o in orphans if kept[o] not in lost)}")
    if existing:
        print("existing decisions kept; fill decision_system, decision_source, source_url and verified_date, then `make seedmap-apply`")
    else:
        print("fill decision_system, decision_source, source_url and verified_date for every row, then `make seedmap-apply` (H2)")
    return rows


def worksheet_to_overrides(rows: list[dict[str, str]], path: Path) -> dict[str, dict[str, str]]:
    """Filled worksheet rows -> validated override rows. The hint column is dropped here and never travels on.
    Worksheet rows are held to one rule more than the overrides file: an owner_review decision needs a source_url
    as well as a verified_date (H2 asks for both)."""
    decided, lines = [], []
    for i, r in enumerate(rows, start=2):
        if not r["decision_system"]:
            filled = [c for c in DECISION_COLUMNS if c != "note" and r[c]]
            if filled:   # a half-filled row is a mistake to fix, never something to skip silently
                raise SystemExit(f"{_rel(path)} line {i}: {r['facility_id']} has {', '.join(filled)} but no decision_system; "
                                 "fill decision_system or clear the row")
            continue
        decided.append({"facility_id": r["facility_id"], "facility_name": r["facility_name"], "health_system_name": r["decision_system"],
                        "mapping_source": r["decision_source"], "source_url": r["source_url"], "verified_date": r["verified_date"],
                        "note": r["note"]})
        lines.append(i)
    out = validate_overrides(decided, path, lines)
    line_of = {normalise_ccn(d["facility_id"]): i for d, i in zip(decided, lines)}
    for fid, r in out.items():
        if r["mapping_source"] == SOURCE_OWNER and not r["source_url"]:
            raise SystemExit(f"{_rel(path)} line {line_of[fid]}: {fid} {SOURCE_OWNER} decisions need a source_url (H2 asks where the decision was checked)")
    return out


def merge_overrides(existing: list[dict[str, str]], decided: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    """Override rows not in the worksheet are kept; a worksheet decision replaces the row for its hospital."""
    by_id = {normalise_ccn(r["facility_id"]): dict(r, facility_id=normalise_ccn(r["facility_id"])) for r in existing}
    by_id.update({fid: {h: r.get(h, "") for h in MAP_HEADERS} for fid, r in decided.items()})
    return [by_id[k] for k in sorted(by_id)]


def apply_worksheet(path: Path = DEFAULT_WORKSHEET, overrides_path: Path | None = None, build=None) -> bool:
    """`hqbi seedmap --apply-worksheet`: merge the worksheet's decisions into the overrides file, then rebuild
    the map as `make seedmap` does (`build`, by default build_seed_map; a test passes a stub). Returns whether
    anything changed. Running it twice changes nothing."""
    if not path.exists():
        raise SystemExit(f"{_rel(path)} does not exist; run `make worksheet` first")
    if overrides_path is None:
        overrides_path = REPO_ROOT / datasets_config()["seeds"]["health_system_overrides"]["file"]
    build = build or build_seed_map
    decided = worksheet_to_overrides(read_worksheet(path), path)
    existing = read_csv_rows(overrides_path, MAP_HEADERS)
    validate_overrides(existing, overrides_path)
    merged = merge_overrides(existing, decided)
    validate_overrides(merged, overrides_path)
    changed = merged != [dict(r, facility_id=normalise_ccn(r["facility_id"])) for r in existing]
    if changed:
        with overrides_path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=MAP_HEADERS, lineterminator="\n")
            w.writeheader()
            w.writerows(merged)
        print(f"wrote {_rel(overrides_path)}: {len(decided)} decision(s) from {_rel(path)}, {len(merged)} override rows in all")
    else:
        print(f"{_rel(overrides_path)} already holds every decision in {_rel(path)} ({len(merged)} rows)")
    _rows, map_changed = build(write=True)
    return changed or map_changed
