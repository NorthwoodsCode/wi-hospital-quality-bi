"""The committed seed files are well formed and consistent with each other (no database; BUILD_SPEC §6.4, D31)."""

from __future__ import annotations

import pytest

from hqbi.config import REPO_ROOT
from hqbi.seedmap import ALLOWED_SOURCES, INDEPENDENT, MAP_HEADERS, SOURCE_OWNER, UNREVIEWED, read_csv_rows, validate_overrides


@pytest.fixture(scope="module")
def seed_map(datasets):
    path = REPO_ROOT / datasets["seeds"]["health_system_map"]["file"]
    if not path.exists():
        pytest.skip("no seed map yet; run make seedmap")
    return read_csv_rows(path, MAP_HEADERS)


@pytest.fixture(scope="module")
def overrides(datasets):
    path = REPO_ROOT / datasets["seeds"]["health_system_overrides"]["file"]
    return validate_overrides(read_csv_rows(path, MAP_HEADERS), path) if path.exists() else {}


def test_seed_headers_match_config(datasets):
    assert datasets["seeds"]["health_system_map"]["expected_headers"] == MAP_HEADERS
    assert datasets["seeds"]["health_system_overrides"]["expected_headers"] == MAP_HEADERS


def test_map_rows_are_well_formed(seed_map):
    assert seed_map, "seed map is empty"
    ids = [r["facility_id"] for r in seed_map]
    assert ids == sorted(ids) and len(set(ids)) == len(ids), "map must be sorted by facility_id with one row per hospital"
    assert all(len(i) == 6 for i in ids), "every facility_id is six characters"
    bad_source = {r["mapping_source"] for r in seed_map} - ALLOWED_SOURCES
    assert not bad_source, f"unknown mapping_source values: {bad_source}"
    for r in seed_map:
        assert r["health_system_name"], f"{r['facility_id']}: blank health_system_name"
        assert (r["health_system_name"] == UNREVIEWED) == (r["mapping_source"] == "none"), f"{r['facility_id']}: Unreviewed <-> source none"
        if r["health_system_name"] == INDEPENDENT:
            assert r["mapping_source"] == SOURCE_OWNER, f"{r['facility_id']}: Independent needs {SOURCE_OWNER}"


def test_every_override_is_reflected_in_the_map(seed_map, overrides):
    by_id = {r["facility_id"]: r for r in seed_map}
    for fid, ov in overrides.items():
        assert fid in by_id, f"override {fid} is not in the map; run make seedmap"
        for col in ("health_system_name", "mapping_source", "verified_date"):
            assert by_id[fid][col] == ov[col], f"{fid}.{col}: map {by_id[fid][col]!r} != override {ov[col]!r}; run make seedmap"
