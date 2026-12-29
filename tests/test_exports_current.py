"""The committed exports/ match a fresh export of the database (ignoring the load timestamp).

Stale files are a warning, not a failure: `make all` runs `test` before `export` (BUILD_SPEC §12), so after a
CMS refresh the exports are regenerated one step later and the owner commits them (DEVIATIONS D41). A missing
export file is still a failure. Skipped under HQBI_SOURCE=fixtures: the fixtures hold every in-scope row but
only a slice of the national rows, so national percentiles and peer counts differ from the committed exports.
"""

from __future__ import annotations

import warnings

import pytest

from hqbi.config import EXPORTS_DIR
from hqbi.export import export, file_hash

IGNORED = ("loaded_at",)


def test_committed_exports_are_current(tmp_path, source):
    if source != "raw":
        pytest.skip("exports are compared only against a full (raw) load")
    committed = sorted(EXPORTS_DIR.glob("*.csv"))
    if not committed:
        pytest.skip("no exports committed yet; run make export")
    export(tmp_path, verbose=False)
    fresh = {p.name: file_hash(p, IGNORED) for p in tmp_path.glob("*.csv")}
    stale = {p.name for p in committed if fresh.get(p.name) != file_hash(p, IGNORED)}
    missing = set(fresh) - {p.name for p in committed}
    assert not missing, f"views without a committed export: {sorted(missing)}; run `make export` and commit"
    if stale:
        warnings.warn(f"exports differ from the database: {sorted(stale)}; `make export` regenerates them, then commit", stacklevel=1)
