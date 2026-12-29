"""Paths, settings and environment for the hqbi package."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"
DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
FIXTURES_DIR = DATA_DIR / "fixtures"
SEED_DIR = DATA_DIR / "seed"
MANIFEST_PATH = DATA_DIR / "manifest.json"
SQL_DIR = REPO_ROOT / "sql"
DOCS_DIR = REPO_ROOT / "docs"
EXPORTS_DIR = REPO_ROOT / "exports"


def load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def settings() -> dict:
    return load_yaml(CONFIG_DIR / "settings.yml")


def datasets_config() -> dict:
    return load_yaml(CONFIG_DIR / "datasets.yml")


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    name: str
    user: str
    password: str

    @classmethod
    def from_env(cls) -> "DbConfig":
        password = os.environ.get("MSSQL_SA_PASSWORD", "")
        if not password:
            raise SystemExit(
                "MSSQL_SA_PASSWORD is not set. Copy .env.example to .env and fill it in (BUILD_SPEC H0)."
            )
        return cls(
            host=os.environ.get("HQBI_DB_HOST", "localhost"),
            port=int(os.environ.get("HQBI_DB_PORT", "1433")),
            name=os.environ.get("HQBI_DB_NAME", "hqbi"),
            user=os.environ.get("HQBI_DB_USER", "sa"),
            password=password,
        )


def is_release() -> bool:
    return os.environ.get("RELEASE", "0").strip() == "1"
