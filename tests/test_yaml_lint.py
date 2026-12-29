"""Every YAML file the project ships must parse. Compose-specific tags such as `!reset` are accepted."""

from __future__ import annotations

import yaml

from hqbi import config

FILES = [
    "docker-compose.yml",
    "docker-compose.override.example.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/pages.yml",
    "config/settings.yml",
    "config/datasets.yml",
]


class TolerantLoader(yaml.SafeLoader):
    """SafeLoader that keeps unknown local tags (Compose's `!reset`, `!override`) as plain values."""


def _unknown(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return loader.construct_mapping(node)


TolerantLoader.add_multi_constructor("!", _unknown)


def test_yaml_files_parse():
    for name in FILES:
        with (config.REPO_ROOT / name).open("r", encoding="utf-8") as fh:
            data = yaml.load(fh, Loader=TolerantLoader)  # noqa: S506 - tolerant SafeLoader subclass
        assert isinstance(data, dict), name
