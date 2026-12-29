"""T1: raw CSV headers equal the expected list in config/datasets.yml; failure prints the diff."""

from __future__ import annotations

import csv

from hqbi.catalog import header_diff
from hqbi.config import REPO_ROOT


def test_t01_source_headers_match_config(datasets, source_manifest, staged_keys):
    assert staged_keys, "no staged datasets in the source manifest"
    for key in staged_keys:
        path = REPO_ROOT / source_manifest["datasets"][key]["file"]
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            header = next(csv.reader(fh))
        diff = header_diff(header, datasets["datasets"][key]["expected_headers"])
        assert not diff, f"{key} ({path.name}): " + "; ".join(diff)
