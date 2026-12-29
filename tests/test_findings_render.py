"""Every finding renders end to end against the database into a scratch copy: templates resolve, the README
blocks are replaced, and no year is thousands-formatted (C4: the published numbers must read correctly)."""

from __future__ import annotations

import re
import shutil

from hqbi.config import REPO_ROOT
from hqbi.findings import write_findings


def test_findings_render_to_scratch(tmp_path):
    readme = tmp_path / "README.md"
    shutil.copy(REPO_ROOT / "README.md", readme)
    dest = write_findings(docs_dir=tmp_path / "docs", readme_path=readme)
    text = dest.read_text(encoding="utf-8")
    assert "## " in text and "No rows." not in text.split("## Data sources")[0].split("## Results with")[0]
    assert not re.search(r"\b2,0\d\d\b", text), "a year was formatted with a thousands separator"
    assert "{" not in text.replace("{{", ""), "an unresolved template placeholder reached the output"
    out = readme.read_text(encoding="utf-8")
    block = out.split("<!-- hqbi:findings:start -->")[1].split("<!-- hqbi:findings:end -->")[0]
    assert block.count("\n- ") == 3
