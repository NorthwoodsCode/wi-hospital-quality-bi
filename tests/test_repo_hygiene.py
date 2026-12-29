"""T16: repository hygiene for the release gate (BUILD_SPEC §12 Phase 8; C2, C6, C8).

Nothing under private/ or data/raw/ is tracked, no .env is tracked, and no term the owner supplied for H6
appears in any tracked text file. The owner's terms live in the gitignored private/H6_TERMS.txt, one per line
(lines starting with # are comments). Without that file the term check is skipped, and warned about under
RELEASE=1, because only the human supplies the terms (H6); the test never invents a list.
"""

from __future__ import annotations

import os
import subprocess
import warnings
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TERMS_FILE = REPO_ROOT / "private" / "H6_TERMS.txt"
TEXT_SUFFIXES = {".md", ".py", ".sql", ".yml", ".yaml", ".txt", ".csv", ".json", ".dax", ".toml", ".cfg", ".ini", ".example", ""}


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def test_t16_nothing_private_or_raw_is_tracked():
    bad = [p for p in _tracked() if p.startswith(("private/", "data/raw/")) or Path(p).name == ".env"]
    assert not bad, f"tracked files that must stay out of the repository (C6, C8): {bad}"


def test_t16_h6_terms_absent_from_tracked_files():
    if not TERMS_FILE.exists():
        if os.environ.get("RELEASE", "0") == "1":
            warnings.warn("H6: private/H6_TERMS.txt not found, so the owner's term check did not run", stacklevel=1)
        pytest.skip("no private/H6_TERMS.txt; the owner supplies the terms at H6")
    terms = [t.strip() for t in TERMS_FILE.read_text(encoding="utf-8").splitlines() if t.strip() and not t.startswith("#")]
    assert terms, "private/H6_TERMS.txt holds no terms"
    hits = []
    for rel in _tracked():
        path = REPO_ROOT / rel
        if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8").lower()
        except UnicodeDecodeError:
            continue
        hits += [(rel, t) for t in terms if t.lower() in text]
    assert not hits, f"H6 terms found in tracked files: {hits[:20]}"
