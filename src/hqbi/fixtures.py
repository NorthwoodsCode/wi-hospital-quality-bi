"""Write small real slices of the raw files to data/fixtures/ (BUILD_SPEC §11 Fixtures).

For every dataset within settings.pipeline_phase: all rows for the in-scope states, plus about
thirty out-of-state rows chosen deterministically (first occurrences in file order) so that every
sentinel string in every numeric column, leading-zero CCNs and letter-suffixed CCNs are present.
For HRRP the whole hospital (all six measure rows) is taken so hospitals stay complete. A file with no
State column is sliced by CCN (`fixture_scope: ccn`: the in-scope hospitals of the hgi file, plus any in-scope
CCN seen in the other state-bearing files) or, for a small lookup file, copied whole. Fixtures are always
plain CSV with the header on the first line, whatever the source layout. CI loads fixtures only. A fixtures
manifest mirrors data/manifest.json with the fixture paths.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

from hqbi.catalog import load_manifest
from hqbi.config import FIXTURES_DIR, REPO_ROOT, datasets_config, settings
from hqbi.naming import snake
from hqbi.reader import read_table

NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")
THOUSANDS_RE = re.compile(r"^-?\d{1,3}(,\d{3})+$")    # '1,110': a number written with separators, one example suffices
THOUSANDS_CLASS = "<thousands-separated number>"
MIN_EXTRA_ROWS = 30
MIN_LEADING_ZERO = 10
MIN_LETTER_CCN = 2
CCN_COLUMNS = ("facility_id", "hospital_ccn")


def sentinel_class(value: str) -> str | None:
    """The value a fixture must contain an example of: a sentinel string as itself, any thousands-separated
    number as one class, a plain number or blank as nothing."""
    v = value.strip()
    if not v or NUM_RE.match(v):
        return None
    if THOUSANDS_RE.match(v):
        return THOUSANDS_CLASS
    return v


def _wanted_sentinels(rows: list[list[str]], num_idx: list[int]) -> set[tuple[int, str]]:
    wanted: set[tuple[int, str]] = set()
    for row in rows:
        for i in num_idx:
            c = sentinel_class(row[i])
            if c is not None:
                wanted.add((i, c))
    return wanted


def ccn_index(idx: dict[str, int]) -> int | None:
    for name in CCN_COLUMNS:
        if name in idx:
            return idx[name]
    return None


def select_rows(header: list[str], rows: list[list[str]], ds_cfg: dict, states: list[str],
                scope_ccns: set[str] | None = None) -> list[list[str]]:
    idx = {snake(h): i for i, h in enumerate(header)}
    state_i = idx.get("state")
    fid_i = ccn_index(idx)
    num_idx = [idx[c] for c in ds_cfg.get("numeric_columns", []) if c in idx]
    group_i = fid_i if ds_cfg.get("fixture_group_by_facility") else None

    if state_i is None and ds_cfg.get("fixture_scope") != "ccn":   # a lookup file: copy it whole, it is small
        return list(rows)
    if state_i is None:
        if fid_i is None:
            raise SystemExit("fixture_scope: ccn needs a Facility ID or Hospital CCN column")
        if not scope_ccns:
            raise SystemExit("fixture_scope: ccn needs the in-scope CCNs from a state-bearing dataset (hgi) in the manifest")
        in_scope = [r for r in rows if r[fid_i].strip() in scope_ccns]
    else:
        in_scope = [r for r in rows if r[state_i].strip() in states]
    chosen_keys: set[str] = {r[fid_i] for r in in_scope} if fid_i is not None else set()

    still_wanted = _wanted_sentinels(rows, num_idx) - _wanted_sentinels(in_scope, num_idx)
    extra: list[list[str]] = []
    leading_zero = sum(1 for r in in_scope if fid_i is not None and r[fid_i].startswith("0"))
    letters = sum(1 for r in in_scope if fid_i is not None and re.search(r"[A-Za-z]", r[fid_i]))

    def take(row: list[str]) -> None:
        nonlocal leading_zero, letters
        if group_i is not None:
            key = row[group_i]
            if key in chosen_keys:
                return
            chosen_keys.add(key)
            block = [r for r in rows if r[group_i] == key]
        else:
            if fid_i is not None:
                if row[fid_i] in chosen_keys:
                    return
                chosen_keys.add(row[fid_i])
            block = [row]
        for r in block:
            extra.append(r)
            if fid_i is not None and r[fid_i].startswith("0"):
                leading_zero += 1
            if fid_i is not None and re.search(r"[A-Za-z]", r[fid_i]):
                letters += 1
            for i in num_idx:
                still_wanted.discard((i, sentinel_class(r[i]) or ""))

    has_letter_ccn = fid_i is not None and any(re.search(r"[A-Za-z]", r[fid_i]) for r in rows)
    for row in rows:
        if state_i is not None and row[state_i].strip() in states:
            continue
        if state_i is None and fid_i is not None and row[fid_i].strip() in scope_ccns:
            continue
        need_sentinel = any((i, sentinel_class(row[i]) or "") in still_wanted for i in num_idx)
        need_zero = leading_zero < MIN_LEADING_ZERO and fid_i is not None and row[fid_i].startswith("0")
        need_letter = has_letter_ccn and letters < MIN_LETTER_CCN and fid_i is not None and bool(re.search(r"[A-Za-z]", row[fid_i]))
        need_count = len(extra) < MIN_EXTRA_ROWS
        if need_sentinel or need_zero or need_letter or need_count:
            take(row)
        if not still_wanted and leading_zero >= MIN_LEADING_ZERO and len(extra) >= MIN_EXTRA_ROWS and (not has_letter_ccn or letters >= MIN_LETTER_CCN):
            break
    if still_wanted:
        missing = ", ".join(f"{header[i]}={v!r}" for i, v in sorted(still_wanted))
        raise SystemExit(f"fixture selection could not cover every sentinel: {missing}")
    if fid_i is not None and leading_zero < MIN_LEADING_ZERO:
        raise SystemExit(f"fixture selection found only {leading_zero} leading-zero CCN rows, need {MIN_LEADING_ZERO} (§11)")
    if has_letter_ccn and letters < MIN_LETTER_CCN:
        raise SystemExit(f"fixture selection found only {letters} letter-suffixed CCN rows, need {MIN_LETTER_CCN}")
    return in_scope + extra


def make_fixtures() -> dict:
    cfg = datasets_config()
    st = settings()
    states = [s.strip() for s in st["states"]]
    phase = int(st.get("pipeline_phase", 1))
    manifest = load_manifest()
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    out: dict = {"source": "fixtures", "note": "real rows sliced from data/raw by `hqbi fixtures`; see BUILD_SPEC §11", "datasets": {}}
    active = {k: e for k, e in manifest["datasets"].items()
              if cfg["datasets"].get(k) is not None and int(cfg["datasets"][k].get("phase", 99)) <= phase}
    tables = {k: read_table(REPO_ROOT / e["file"], e.get("layout")) for k, e in active.items()}
    scope_ccns: set[str] = set()              # in-scope CCNs from every state-bearing file, for CCN-scoped files
    for key, (header, rows) in tables.items():
        idx = {snake(h): i for i, h in enumerate(header)}
        fid_i, state_i = ccn_index(idx), idx.get("state")
        if fid_i is not None and state_i is not None:
            scope_ccns |= {r[fid_i].strip() for r in rows if r[state_i].strip() in states}
    for key, entry in active.items():
        ds_cfg = cfg["datasets"][key]
        header, rows = tables[key]
        selected = select_rows(header, rows, ds_cfg, states, scope_ccns)
        dest = FIXTURES_DIR / f"{key}.csv"
        with dest.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(header)
            w.writerows(selected)
        sha = hashlib.sha256(dest.read_bytes()).hexdigest()
        fx_entry = {k: entry[k] for k in ("key", "id", "title", "modified", "released", "download_url", "resolved_by", "source", "source_page") if k in entry}
        fx_entry.update({"file": dest.relative_to(REPO_ROOT).as_posix(), "rows": len(selected), "columns": len(header),
                         "header": header, "sha256": sha, "sliced_from": entry["file"], "source_sha256": entry["sha256"]})
        if "program_fy" in entry:
            fx_entry["program_fy"] = entry["program_fy"]
        out["datasets"][key] = fx_entry
        idx = {snake(h): i for i, h in enumerate(header)}
        if "state" in idx:
            in_scope = sum(1 for r in selected if r[idx["state"]].strip() in states)
        elif ds_cfg.get("fixture_scope") == "ccn":
            in_scope = sum(1 for r in selected if r[ccn_index(idx)].strip() in scope_ccns)
        else:
            in_scope = 0
        print(f"fixtures/{key}.csv: {len(selected)} rows ({in_scope} in {'/'.join(states)}, {len(selected) - in_scope} out of scope)")
    dest = FIXTURES_DIR / "manifest.json"
    with dest.open("w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"wrote {dest.relative_to(REPO_ROOT)}")
    return out
