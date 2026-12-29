"""T12: two consecutive rebuilds give identical counts and export hashes, ignoring the load timestamp.

`make all` is up -> ingest -> load -> transform -> test -> export -> findings. The test repeats the part that
rebuilds tables and files from the landed data (transform + export) twice in-process and compares Q12's counts
and the sha256 of every export with the `loaded_at` column removed (DEVIATIONS D33).
"""

from __future__ import annotations

from pathlib import Path

from hqbi import db
from hqbi.config import SQL_DIR
from hqbi.export import export, file_hash
from hqbi.run_sql import split_batches
from hqbi.transform import transform

IGNORED = ("loaded_at",)


def _counts() -> list[tuple]:
    with db.connect() as conn:
        cur = conn.cursor()
        for batch in split_batches((SQL_DIR / "queries" / "Q12_reconciliation.sql").read_text(encoding="utf-8")):
            cur.execute(batch)
        return cur.fetchall()


def _snapshot(dest: Path) -> tuple[list[tuple], dict[str, str]]:
    transform(verbose=False)
    export(dest, verbose=False)
    return _counts(), {p.name: file_hash(p, IGNORED) for p in sorted(dest.glob("*.csv"))}


def test_t12_rebuild_twice_is_identical(tmp_path):
    counts1, hashes1 = _snapshot(tmp_path / "run1")
    counts2, hashes2 = _snapshot(tmp_path / "run2")
    assert counts1 == counts2, "Q12 counts differ between two consecutive rebuilds"
    assert hashes1 and hashes1 == hashes2, {k: (hashes1.get(k), hashes2.get(k)) for k in set(hashes1) | set(hashes2) if hashes1.get(k) != hashes2.get(k)}
