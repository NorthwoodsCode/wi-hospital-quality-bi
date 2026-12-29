"""SQLAlchemy engine for SQL Server through pymssql, plus wait/ensure helpers."""

from __future__ import annotations

import sys
import time
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from hqbi.config import DbConfig


def _url(cfg: DbConfig, database: str) -> str:
    return (
        f"mssql+pymssql://{quote_plus(cfg.user)}:{quote_plus(cfg.password)}"
        f"@{cfg.host}:{cfg.port}/{database}?charset=utf8"
    )


def engine(cfg: DbConfig | None = None, database: str | None = None) -> Engine:
    cfg = cfg or DbConfig.from_env()
    return create_engine(_url(cfg, database or cfg.name), future=True, pool_pre_ping=True)


def wait_for_db(timeout_s: int = 180, cfg: DbConfig | None = None) -> None:
    """Block until SQL Server answers SELECT 1 on the master database, or exit non-zero."""
    cfg = cfg or DbConfig.from_env()
    eng = engine(cfg, database="master")
    deadline = time.monotonic() + timeout_s
    last_error = "no attempt made"
    while time.monotonic() < deadline:
        try:
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            print(f"SQL Server is accepting connections on {cfg.host}:{cfg.port}")
            return
        except Exception as exc:  # noqa: BLE001 - any driver error means "not yet"
            last_error = str(exc).splitlines()[0][:200]
            time.sleep(3)
    print(f"SQL Server not reachable after {timeout_s}s: {last_error}", file=sys.stderr)
    raise SystemExit(1)


def ensure_database(cfg: DbConfig | None = None) -> None:
    """Create the project database if it does not exist (CREATE DATABASE needs autocommit)."""
    cfg = cfg or DbConfig.from_env()
    eng = engine(cfg, database="master")
    with eng.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        exists = conn.execute(
            text("SELECT 1 FROM sys.databases WHERE name = :name"), {"name": cfg.name}
        ).scalar()
        if not exists:
            conn.execute(text(f"CREATE DATABASE [{cfg.name}]"))
            print(f"created database {cfg.name}")
