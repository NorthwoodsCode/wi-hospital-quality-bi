"""The committed fixtures satisfy BUILD_SPEC §11 (no database needed; raw-file comparisons skip when data/raw is absent)."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

import pytest

from hqbi.config import FIXTURES_DIR, REPO_ROOT
from hqbi.fixtures import MIN_LEADING_ZERO, MIN_LETTER_CCN, ccn_index, sentinel_class
from hqbi.naming import snake
from hqbi.reader import read_table


def _read(path, layout=None):
    return read_table(path, layout)


def _raw_layout(datasets, key):
    return datasets["datasets"][key].get("layout")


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


def _scope_ccns(fx_manifest, states):
    """In-scope CCNs from the state-bearing fixtures (what a CCN-scoped fixture must contain)."""
    ccns = set()
    for entry in fx_manifest["datasets"].values():
        header, rows = _read(REPO_ROOT / entry["file"])
        idx = {snake(h): i for i, h in enumerate(header)}
        fid, st = ccn_index(idx), idx.get("state")
        if fid is not None and st is not None:
            ccns |= {r[fid].strip() for r in rows if r[st].strip() in states}
    return ccns


def test_fixtures_cover_scope_and_edge_cases(fx_manifest, datasets, settings):
    states = set(settings["states"])
    scope_ccns = _scope_ccns(fx_manifest, states)
    for key, entry in fx_manifest["datasets"].items():
        header, rows = _read(REPO_ROOT / entry["file"])
        idx = {snake(h): i for i, h in enumerate(header)}
        ds_cfg = datasets["datasets"][key]
        if "state" not in idx and ds_cfg.get("fixture_scope") != "ccn":   # a lookup file copied whole (footnote crosswalk)
            raw_path = REPO_ROOT / entry["sliced_from"]
            if raw_path.exists():
                assert _read(raw_path, _raw_layout(datasets, key))[1] == rows, f"{key}: lookup fixture must equal the raw file"
            continue
        fid = ccn_index(idx)
        if "state" in idx:
            st = idx["state"]
            in_scope = [r for r in rows if r[st] in states]
            out = [r for r in rows if r[st] not in states]
        else:                                  # CCN-scoped (the supplemental files carry no State column)
            in_scope = [r for r in rows if r[fid].strip() in scope_ccns]
            out = [r for r in rows if r[fid].strip() not in scope_ccns]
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
        raw_header, raw_rows = _read(raw_path, _raw_layout(datasets, key))
        assert raw_header == header
        if "state" in idx:
            raw_in_scope = sum(1 for r in raw_rows if r[st] in states)
        else:
            raw_in_scope = sum(1 for r in raw_rows if r[fid].strip() in scope_ccns)
        assert len(in_scope) == raw_in_scope, f"{key}: not every in-scope row is in the fixture"
        num_idx = [idx[c] for c in ds_cfg.get("numeric_columns", []) if c in idx]
        raw_sentinels = {(i, sentinel_class(r[i])) for r in raw_rows for i in num_idx if sentinel_class(r[i])}
        fx_sentinels = {(i, sentinel_class(r[i])) for r in rows for i in num_idx if sentinel_class(r[i])}
        assert raw_sentinels <= fx_sentinels, f"{key}: sentinels missing from fixtures: {raw_sentinels - fx_sentinels}"
        raw_letters = sum(1 for r in raw_rows if re.search(r"[A-Za-z]", r[fid]))
        if raw_letters:
            fx_letters = sum(1 for r in rows if re.search(r"[A-Za-z]", r[fid]))
            assert fx_letters >= min(MIN_LETTER_CCN, raw_letters), f"{key}: too few letter-suffixed CCNs in fixtures ({fx_letters})"
