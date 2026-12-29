"""T1: raw CSV headers equal the expected list in config/datasets.yml; failure prints the diff."""

from __future__ import annotations

from hqbi.catalog import header_diff
from hqbi.config import REPO_ROOT
from hqbi.reader import read_header


def test_t01_source_headers_match_config(datasets, source_manifest, staged_keys):
    assert staged_keys, "no staged datasets in the source manifest"
    for key in staged_keys:
        entry = source_manifest["datasets"][key]
        path = REPO_ROOT / entry["file"]
        header = read_header(path, entry.get("layout"))
        diff = header_diff(header, datasets["datasets"][key]["expected_headers"])
        assert not diff, f"{key} ({path.name}): " + "; ".join(diff)
