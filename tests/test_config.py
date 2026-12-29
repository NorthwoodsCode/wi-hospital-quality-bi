"""Phase 0 smoke checks: the config files parse and say what the spec requires."""

from __future__ import annotations

import re

from hqbi import config


def test_settings_have_spec_defaults(settings):
    assert settings["states"] == ["WI"]
    assert settings["low_volume_threshold"] == 25
    assert settings["min_peers_for_z"] == 10
    assert settings["outlier_fence_multiplier"] == 1.5
    assert settings["in_scope_hospital_band"]["min"] < settings["in_scope_hospital_band"]["max"]


def test_datasets_declare_required_keys(datasets):
    required = {"hgi", "hrrp", "unplanned", "footnotes"}
    assert required <= set(datasets["datasets"])
    for key, ds in datasets["datasets"].items():
        assert ds["id"], key
        if ds.get("source") == "cms_zip":          # a ZIP outside the catalog: fixed URL, member and layout instead of a title filter
            assert ds["url"].startswith("https://www.cms.gov/files/zip/"), key
            assert ds["zip_member"] and ds["verified_title"] and ds["source_page"], key
            assert ds["layout"]["format"] == "tsv" and ds["layout"]["stop_at_first_cell"], key
            assert ds.get("fixture_scope") == "ccn", f"{key}: a file without a State column needs fixture_scope: ccn"
        elif ds.get("source") == "pdc_archive":    # a dated snapshot of the catalog archive: a prior year of a current file
            assert ds["url"].startswith("https://data.cms.gov/provider-data/sites/default/files/dataset-archives/"), key
            assert ds["archive_listing"].startswith("https://data.cms.gov/provider-data/api/1/archive/"), key
            assert ds["zip_member"].endswith(".csv") and ds["verified_title"] and ds["source_page"] and ds["title_must_contain"], key
            assert re.search(r"_fy\d{4}$", key) and ds.get("program_fy_regex"), f"{key}: a prior-year key is named <table>_fy<nnnn> and parses its FY from the file name"
            current = re.sub(r"_fy\d{4}$", "", key)
            assert ds["expected_headers"] == datasets["datasets"][current]["expected_headers"], f"{key}: must share the header of {current}"
            assert ds["natural_key"] == datasets["datasets"][current]["natural_key"], key
        else:
            assert ds["title_must_contain"], key
        headers = ds["expected_headers"]
        assert len(headers) == len(set(headers)), f"{key}: duplicate expected header"


def test_repo_paths_exist():
    assert (config.SQL_DIR / "00_schemas.sql").is_file()
    assert (config.CONFIG_DIR / "settings.yml").is_file()
    assert config.REPO_ROOT.joinpath("BUILD_SPEC.md").is_file()
