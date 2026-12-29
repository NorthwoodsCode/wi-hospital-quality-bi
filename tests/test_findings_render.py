"""Every finding renders end to end against the database into a scratch copy: templates resolve, the README
blocks are replaced, and no label column (a year, an id, a code) is thousands-formatted (C4: the published
numbers must read correctly). A finding is allowed to return no rows ("No rows."), as T10 allows."""

from __future__ import annotations

import shutil

from hqbi.config import REPO_ROOT
from hqbi.findings import PLAIN_INT_RE, write_findings


def markdown_tables(text: str):
    """Yield (headers, rows) for every pipe table in a markdown document."""
    lines = text.splitlines()
    i = 0
    while i < len(lines) - 1:
        if lines[i].startswith("|") and lines[i + 1].startswith("|---"):
            headers = [c.strip() for c in lines[i].strip("|").split("|")]
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].startswith("|"):
                rows.append([c.strip() for c in lines[j].strip("|").split("|")])
                j += 1
            yield headers, rows
            i = j
        else:
            i += 1


def test_findings_render_to_scratch(tmp_path):
    readme = tmp_path / "README.md"
    shutil.copy(REPO_ROOT / "README.md", readme)
    dest = write_findings(docs_dir=tmp_path / "docs", readme_path=readme)
    text = dest.read_text(encoding="utf-8")
    assert text.count("\n## ") >= 3
    assert "{" not in text.replace("{{", ""), "an unresolved template placeholder reached the output"
    for headers, rows in markdown_tables(text):
        for k, h in enumerate(headers):
            if PLAIN_INT_RE.search(h):
                bad = [r[k] for r in rows if k < len(r) and "," in r[k]]
                assert not bad, f"label column {h!r} rendered with a thousands separator: {bad[:3]}"
    out = readme.read_text(encoding="utf-8")
    block = out.split("<!-- hqbi:findings:start -->")[1].split("<!-- hqbi:findings:end -->")[0]
    assert block.count("\n- ") == 3
    assert "FY 2,0" not in out and "FY 2,0" not in text
