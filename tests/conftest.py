"""Shared pytest fixtures. Database-backed tests (T1-T14) read the connection from .env / the
environment, and the data source from HQBI_SOURCE (raw by default, fixtures in CI)."""

from __future__ import annotations

import os
import re

import pytest
from sqlalchemy import text

from hqbi import config


def _load_dotenv() -> None:
    """Make .env visible to pytest when it is run directly rather than through make.
    Exported variables win (setdefault), so CI's HQBI_SOURCE=fixtures is never overridden; keep HQBI_SOURCE out of .env."""
    path = config.REPO_ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


@pytest.fixture(scope="session")
def settings() -> dict:
    return config.settings()


@pytest.fixture(scope="session")
def datasets() -> dict:
    return config.datasets_config()


@pytest.fixture(scope="session")
def source() -> str:
    from hqbi.land import source_name

    return source_name()


@pytest.fixture(scope="session")
def source_manifest(source) -> dict:
    from hqbi.land import load_source_manifest

    return load_source_manifest(source)


@pytest.fixture(scope="session")
def engine():
    from hqbi.db import engine as make_engine

    return make_engine()


@pytest.fixture(scope="session")
def db(engine):
    """Small query helper: db.scalar(sql), db.rows(sql) -> list of tuples."""

    class _Db:
        def scalar(self, sql: str, **params):
            with engine.connect() as conn:
                return conn.execute(text(sql), params).scalar()

        def rows(self, sql: str, **params):
            with engine.connect() as conn:
                return [tuple(r) for r in conn.execute(text(sql), params).fetchall()]

        def exists(self, qualified: str) -> bool:
            return self.scalar("SELECT OBJECT_ID(:n)", n=qualified) is not None

    return _Db()


PENALTY_KEY_RE = re.compile(r"^penalty_fy(\d{4})$")


def stg_location(key: str, alias: str = "", reject_alias: str = "") -> tuple[str, str, str]:
    """Where a raw dataset key is staged: (stg table, predicate on the stg table, predicate on its reject table).
    Most keys stage into stg.<key>. The payment adjustment files (one raw table per program FY) share stg.penalty,
    split by program_fy; their rejects are split by _source_file because a reject's FY may be unparsed.
    alias / reject_alias ('s.', 'r.') qualify the column when the predicate sits in a join."""
    m = PENALTY_KEY_RE.match(key)
    if m:
        return ("penalty", f"{alias}program_fy = {int(m.group(1))}",
                f"{reject_alias}_source_file IN (SELECT _source_file FROM raw.[{key}])")
    return key, "1 = 1", "1 = 1"


@pytest.fixture(scope="session")
def stg_of():
    return stg_location


@pytest.fixture(scope="session")
def staged_keys(datasets, settings, source_manifest) -> list[str]:
    """Dataset keys whose phase is built and that are present in the source manifest."""
    phase = int(settings.get("pipeline_phase", 1))
    return [k for k in source_manifest["datasets"] if k in datasets["datasets"] and int(datasets["datasets"][k].get("phase", 99)) <= phase]
