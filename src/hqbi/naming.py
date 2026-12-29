"""Column-name convention shared by the loader, the tests and the fixtures writer (BUILD_SPEC §5)."""

from __future__ import annotations

import re


def snake(name: str) -> str:
    """CSV header -> raw column name: `City/Town` -> city_town, `ZIP Code` -> zip_code."""
    return re.sub(r"[^0-9A-Za-z]+", "_", name.strip()).strip("_").lower()
