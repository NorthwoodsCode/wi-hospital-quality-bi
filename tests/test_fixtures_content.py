"""The committed fixtures satisfy BUILD_SPEC §11 (no database needed; raw-file comparisons skip when data/raw is absent)."""

from __future__ import annotations

import csv
import hashlib
import json
import re

import pytest

from hqbi.config import FIXTURES_DIR, REPO_ROOT
from collections import Counter

from hqbi.fixtures import MIN_LEADING_ZERO, MIN_LETTER_CCN, NUM_RE
from hqbi.naming import snake


def _read(path):
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        return next(reader), list(reader)


@pytest.fixture(scope="module")
def fx_manifest():
    path = FIXTURES_DIR / "manifest.json"
    if not path.exists():
        pytest.skip("no fixtures manifest; run make fixtures")
    return json.loads(path.read_text(encoding="utf-8"))


def test_fixture_files_match_manifest(fx_manifest, datasets):
    for key, entry in fx_manifest["datasets"].items():
        path = REPO_ROOT / entry["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], f"{key}: sha256 differs from fixtures manifest"
        header, rows = _read(path)
        assert header == datasets["datasets"][key]["expected_headers"], f"{key}: fixture header differs from config"
        assert len(rows) == entry["rows"]


def test_fixtures_cover_scope_and_edge_cases(fx_manifest, datasets, settings):
    states = set(settings["states"])
    for key, entry in fx_manifest["datasets"].items():
        header, rows = _read(REPO_ROOT / entry["file"])
        idx = {snake(h): i for i, h in enumerate(header)}
        if "state" not in idx:                 # a lookup file copied whole (footnote crosswalk)
            raw_path = REPO_ROOT / entry["sliced_from"]
            if raw_path.exists():
                assert _read(raw_path)[1] == rows, f"{key}: lookup fixture must equal the raw file"
            continue
        fid, st = idx["facility_id"], idx["state"]
        in_scope = [r for r in rows if r[st] in states]
        out = [r for r in rows if r[st] not in states]
        assert in_scope and out, f"{key}: fixtures need in-scope and out-of-state rows"
        assert sum(1 for r in rows if r[fid].startswith("0")) >= MIN_LEADING_ZERO, f"{key}: too few leading-zero CCNs"
        if datasets["datasets"][key].get("fixture_group_by_facility"):   # whole hospitals: every kept CCN has the modal row count
            per_fid = Counter(r[fid] for r in rows)
            modal = Counter(per_fid.values()).most_common(1)[0][0]
            partial = {f: n for f, n in per_fid.items() if n != modal}
            assert not partial, f"{key}: fixture_group_by_facility promises whole hospitals; these have other than {modal} rows: {partial}"
        raw_path = REPO_ROOT / entry["sliced_from"]
        if not raw_path.exists():
            continue
        raw_header, raw_rows = _read(raw_path)
        assert raw_header == header
        assert len(in_scope) == sum(1 for r in raw_rows if r[st] in states), f"{key}: not every in-scope row is in the fixture"
        num_idx = [idx[c] for c in datasets["datasets"][key].get("numeric_columns", []) if c in idx]
        raw_sentinels = {(i, r[i].strip()) for r in raw_rows for i in num_idx if r[i].strip() and not NUM_RE.match(r[i].strip())}
        fx_sentinels = {(i, r[i].strip()) for r in rows for i in num_idx if r[i].strip() and not NUM_RE.match(r[i].strip())}
        assert raw_sentinels <= fx_sentinels, f"{key}: sentinels missing from fixtures: {raw_sentinels - fx_sentinels}"
        raw_letters = sum(1 for r in raw_rows if re.search(r"[A-Za-z]", r[fid]))
        if raw_letters:
            fx_letters = sum(1 for r in rows if re.search(r"[A-Za-z]", r[fid]))
            assert fx_letters >= min(MIN_LETTER_CCN, raw_letters), f"{key}: too few letter-suffixed CCNs in fixtures ({fx_letters})"
