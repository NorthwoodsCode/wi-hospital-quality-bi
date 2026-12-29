"""Shared pytest fixtures. Database-backed tests arrive with Phase 2."""

from __future__ import annotations

import pytest

from hqbi import config


@pytest.fixture(scope="session")
def settings() -> dict:
    return config.settings()


@pytest.fixture(scope="session")
def datasets() -> dict:
    return config.datasets_config()
