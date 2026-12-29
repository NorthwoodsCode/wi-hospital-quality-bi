"""Write small real slices of the raw files to data/fixtures/ (BUILD_SPEC §11 Fixtures).

For every dataset within settings.pipeline_phase: all rows for the in-scope states, plus about
thirty out-of-state rows chosen deterministically (first occurrences in file order) so that every
sentinel string in every numeric column, leading-zero CCNs and letter-suffixed CCNs are present.
For HRRP the whole hospital (all six measure rows) is taken so hospitals stay complete. CI loads
fixtures only. A fixtures manifest mirrors data/manifest.json with the fixture paths.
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

NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")
MIN_EXTRA_ROWS = 30
MIN_LEADING_ZERO = 10
MIN_LETTER_CCN = 2


def _wanted_sentinels(rows: list[list[str]], num_idx: list[int]) -> set[tuple[int, str]]:
    wanted: set[tuple[int, str]] = set()
    for row in rows:
        for i in num_idx:
            v = row[i].strip()
            if v and not NUM_RE.match(v):
                wanted.add((i, v))
    return wanted


def select_rows(header: list[str], rows: list[list[str]], ds_cfg: dict, states: list[str]) -> list[list[str]]:
    idx = {snake(h): i for i, h in enumerate(header)}
    state_i = idx.get("state")
    fid_i = idx.get("facility_id")
    num_idx = [idx[c] for c in ds_cfg.get("numeric_columns", []) if c in idx]
    group_i = fid_i if ds_cfg.get("fixture_group_by_facility") else None

    if state_i is None:                       # a lookup file (no State column): copy it whole, it is small
        return list(rows)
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
                still_wanted.discard((i, r[i].strip()))

    has_letter_ccn = fid_i is not None and any(re.search(r"[A-Za-z]", r[fid_i]) for r in rows)
    for row in rows:
        if state_i is not None and row[state_i].strip() in states:
            continue
        need_sentinel = any((i, row[i].strip()) in still_wanted for i in num_idx)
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
    for key, entry in manifest["datasets"].items():
        ds_cfg = cfg["datasets"].get(key)
        if ds_cfg is None or int(ds_cfg.get("phase", 99)) > phase:
            continue
        path = REPO_ROOT / entry["file"]
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            header = next(reader)
            rows = list(reader)
        selected = select_rows(header, rows, ds_cfg, states)
        dest = FIXTURES_DIR / f"{key}.csv"
        with dest.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(header)
            w.writerows(selected)
        sha = hashlib.sha256(dest.read_bytes()).hexdigest()
        fx_entry = {k: entry[k] for k in ("key", "id", "title", "modified", "released", "download_url", "resolved_by") if k in entry}
        fx_entry.update({"file": dest.relative_to(REPO_ROOT).as_posix(), "rows": len(selected), "columns": len(header),
                         "header": header, "sha256": sha, "sliced_from": entry["file"], "source_sha256": entry["sha256"]})
        if "program_fy" in entry:
            fx_entry["program_fy"] = entry["program_fy"]
        out["datasets"][key] = fx_entry
        in_scope = sum(1 for r in selected if "state" in {snake(h) for h in header} and r[[snake(h) for h in header].index("state")].strip() in states)
        print(f"fixtures/{key}.csv: {len(selected)} rows ({in_scope} in {'/'.join(states)}, {len(selected) - in_scope} out of state)")
    dest = FIXTURES_DIR / "manifest.json"
    with dest.open("w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"wrote {dest.relative_to(REPO_ROOT)}")
    return out
