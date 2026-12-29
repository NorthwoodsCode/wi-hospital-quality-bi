"""Build data/seed/health_system_map.csv (BUILD_SPEC §6.4).

Order: in-scope hospitals from stg.hgi -> join the AHRQ Compendium hospital linkage file on CCN
(mapping_source ahrq_2023) -> unmatched hospitals become 'Unreviewed' (mapping_source none) ->
data/seed/health_system_overrides.csv wins last. The file is sorted by facility_id so it only
changes when the inputs do. The list of 'Unreviewed' hospitals is printed for the owner (H2).

The AHRQ site cannot be fetched by the build (DEVIATIONS D11); the owner saves the linkage file
under settings.ahrq_linkage_dir. When no file is there the map is still written, with every
hospital 'Unreviewed', and a warning says so.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from hqbi import db
from hqbi.config import REPO_ROOT, SEED_DIR, datasets_config, settings

MAP_HEADERS = ["facility_id", "facility_name", "health_system_name", "mapping_source", "source_url", "verified_date", "note"]
UNREVIEWED = "Unreviewed"
CCN_COLUMNS = ("ccn",)
SYS_ID_COLUMNS = ("health_sys_id",)
SYS_NAME_COLUMNS = ("health_sys_name",)


def _find_linkage_file(directory: Path) -> Path | None:
    if not directory.exists():
        return None
    candidates = sorted(p for p in directory.iterdir() if p.suffix.lower() in (".csv", ".xlsx", ".xls") and "linkage" in p.name.lower())
    if not candidates:
        candidates = sorted(p for p in directory.iterdir() if p.suffix.lower() in (".csv", ".xlsx"))
    return candidates[0] if candidates else None


def read_ahrq_linkage(path: Path) -> dict[str, tuple[str, str]]:
    """CCN -> (system id, system name) from the AHRQ hospital linkage file (CSV or workbook)."""
    import pandas as pd

    if path.suffix.lower() == ".csv":
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding_errors="replace")
    else:
        frame = pd.read_excel(path, dtype=str, sheet_name=0).fillna("")
    cols = {c.strip().lower(): c for c in frame.columns}

    def pick(options: tuple[str, ...], what: str) -> str:
        for o in options:
            if o in cols:
                return cols[o]
        raise SystemExit(f"{path.name}: no {what} column among {list(frame.columns)}; update CCN/SYS columns in hqbi.seedmap")

    ccn_col, id_col, name_col = pick(CCN_COLUMNS, "CCN"), pick(SYS_ID_COLUMNS, "system id"), pick(SYS_NAME_COLUMNS, "system name")
    out: dict[str, tuple[str, str]] = {}
    for ccn, sid, sname in zip(frame[ccn_col], frame[id_col], frame[name_col]):
        ccn = str(ccn).strip()
        if not ccn:
            continue
        if ccn.isdigit() and len(ccn) < 6:
            ccn = ccn.zfill(6)
        if ccn in out and out[ccn] != (str(sid).strip(), str(sname).strip()):
            print(f"WARNING AHRQ: CCN {ccn} appears with two different systems; first kept", file=sys.stderr)
            continue
        out[ccn] = (str(sid).strip(), str(sname).strip())
    return out


def read_csv_rows(path: Path, headers: list[str]) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != headers:
            raise SystemExit(f"{path.relative_to(REPO_ROOT)}: header {reader.fieldnames} differs from {headers}")
        return [{k: (v or "").strip() for k, v in row.items()} for row in reader]


def in_scope_hospitals(states: list[str]) -> list[tuple[str, str, str]]:
    with db.connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT OBJECT_ID('stg.hgi')")
        if cur.fetchone()[0] is None:
            raise SystemExit("stg.hgi does not exist; run `make load` and `make transform` first")
        placeholders = ", ".join(["%s"] * len(states))
        cur.execute(f"SELECT facility_id, facility_name, city FROM stg.hgi WHERE state IN ({placeholders}) ORDER BY facility_id", tuple(states))
        return [(r[0], r[1], r[2]) for r in cur.fetchall()]


def build_seed_map(write: bool = True) -> list[dict[str, str]]:
    st = settings()
    cfg = datasets_config()
    states = [s.strip() for s in st["states"]]
    map_path = REPO_ROOT / cfg["seeds"]["health_system_map"]["file"]
    overrides_path = REPO_ROOT / cfg["seeds"]["health_system_overrides"]["file"]
    linkage_dir = REPO_ROOT / st.get("ahrq_linkage_dir", "data/raw/ahrq/2023")
    source_url = st.get("ahrq_source_url", "")

    hospitals = in_scope_hospitals(states)
    linkage_file = _find_linkage_file(linkage_dir)
    linkage: dict[str, tuple[str, str]] = {}
    if linkage_file is None:
        print(f"WARNING: no AHRQ linkage file under {linkage_dir.relative_to(REPO_ROOT)}; every hospital is '{UNREVIEWED}' "
              f"until the owner saves the file there (DEVIATIONS D11) and reruns `make seedmap`", file=sys.stderr)
    else:
        linkage = read_ahrq_linkage(linkage_file)
        print(f"AHRQ linkage file: {linkage_file.relative_to(REPO_ROOT)} ({len(linkage):,} CCNs)")

    rows: list[dict[str, str]] = []
    for fid, name, _city in hospitals:
        hit = linkage.get(fid)
        if hit and hit[1]:
            rows.append({"facility_id": fid, "facility_name": name, "health_system_name": hit[1], "mapping_source": "ahrq_2023",
                         "source_url": source_url, "verified_date": "", "note": f"AHRQ health_sys_id {hit[0]}" if hit[0] else ""})
        else:
            rows.append({"facility_id": fid, "facility_name": name, "health_system_name": UNREVIEWED, "mapping_source": "none",
                         "source_url": "", "verified_date": "", "note": "no AHRQ 2023 match" if linkage else "AHRQ file not available"})

    overrides = {r["facility_id"]: r for r in read_csv_rows(overrides_path, MAP_HEADERS)}
    by_id = {r["facility_id"]: r for r in rows}
    applied = 0
    for fid, ov in overrides.items():
        if fid not in by_id:
            print(f"WARNING override for {fid} is not an in-scope hospital; ignored", file=sys.stderr)
            continue
        if not ov["health_system_name"] or not ov["mapping_source"]:
            raise SystemExit(f"override for {fid} needs health_system_name and mapping_source")
        merged = dict(ov)
        merged["facility_name"] = merged["facility_name"] or by_id[fid]["facility_name"]
        by_id[fid] = merged
        applied += 1
    rows = [by_id[k] for k in sorted(by_id)]

    unreviewed = [r for r in rows if r["health_system_name"] == UNREVIEWED]
    by_source: dict[str, int] = {}
    for r in rows:
        by_source[r["mapping_source"]] = by_source.get(r["mapping_source"], 0) + 1
    print(f"in-scope hospitals: {len(rows):,}; by mapping_source: " + ", ".join(f"{k} {v}" for k, v in sorted(by_source.items()))
          + f"; overrides applied: {applied}")
    if unreviewed:
        print(f"\n{len(unreviewed)} hospital(s) still '{UNREVIEWED}' (H2: review and record each in {overrides_path.relative_to(REPO_ROOT)}):")
        for r in unreviewed:
            print(f"  {r['facility_id']}  {r['facility_name']}")

    if write:
        SEED_DIR.mkdir(parents=True, exist_ok=True)
        with map_path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=MAP_HEADERS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        if not overrides_path.exists():
            with overrides_path.open("w", encoding="utf-8", newline="") as fh:
                csv.DictWriter(fh, fieldnames=MAP_HEADERS, lineterminator="\n").writeheader()
        print(f"\nwrote {map_path.relative_to(REPO_ROOT)} ({len(rows)} rows); rerun `make load` and `make transform` to rebuild dw")
    return rows
