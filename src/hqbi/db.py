"""Connections to SQL Server through pymssql: a SQLAlchemy engine for pandas and tests, a plain
DB-API connection for the loader and the SQL runner, plus wait/ensure helpers."""

from __future__ import annotations

import sys
import time
from urllib.parse import quote_plus

import pymssql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from hqbi.config import DbConfig

TDS_VERSION = "7.4"


def _url(cfg: DbConfig, database: str) -> str:
    return (
        f"mssql+pymssql://{quote_plus(cfg.user)}:{quote_plus(cfg.password)}"
        f"@{cfg.host}:{cfg.port}/{database}?charset=utf8&tds_version={TDS_VERSION}"
    )


def engine(cfg: DbConfig | None = None, database: str | None = None) -> Engine:
    cfg = cfg or DbConfig.from_env()
    return create_engine(_url(cfg, database or cfg.name), future=True, pool_pre_ping=True)


def connect(cfg: DbConfig | None = None, database: str | None = None, autocommit: bool = True):
    """Plain pymssql connection; autocommit by default so DDL and THROW behave per batch."""
    cfg = cfg or DbConfig.from_env()
    return pymssql.connect(server=cfg.host, port=cfg.port, user=cfg.user, password=cfg.password,
                           database=database or cfg.name, charset="UTF-8", autocommit=autocommit,
                           login_timeout=30, tds_version=TDS_VERSION)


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
    with connect(cfg, database="master", autocommit=True) as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM sys.databases WHERE name = %s", (cfg.name,))
        if cur.fetchone() is None:
            cur.execute(f"CREATE DATABASE [{cfg.name}]")
            print(f"created database {cfg.name}")
