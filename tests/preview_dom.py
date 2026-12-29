"""Helpers for the DOM tests of the rendered preview: build a page from a copy of the exports (patched for an
edge case, the synthetic rows labelled as such), open it in a headless Chrome and read the DOM it produced.

The page computes everything in the browser, so a check of what a viewer sees needs a browser. Chrome is the one
`make screenshots` uses; a test that needs it skips where there is none (T17 pattern). The committed exports are
the base: a patch changes a handful of cells (a ratio set to exactly 1.0, a layer count removed) and the test
reads the sentence or the status the page renders for that case. Nothing here is committed or exported.
"""

from __future__ import annotations

import csv
import html
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

from hqbi.config import EXPORTS_DIR
from hqbi.preview import PREVIEW_PATH, PreviewError, build_payload, find_chrome, render_html

Rows = list[dict[str, str]]


def chrome_or_skip() -> str:
    """The Chrome `make screenshots` uses. Skipped on a machine without one; on a CI runner (CI set) a missing Chrome
    is a failure, so a runner image change cannot turn these checks into silent skips."""
    try:
        return find_chrome()
    except PreviewError:
        if os.environ.get("CI"):
            raise AssertionError("CI runner has no Chrome or Chromium on PATH; the DOM checks cannot run") from None
        pytest.skip("no Chrome or Chromium on PATH; the DOM checks run where make screenshots does")


def exports_copy(tmp_path: Path) -> Path:
    """A private copy of exports/ to patch; the committed files are never touched."""
    dest = tmp_path / "exports"
    shutil.copytree(EXPORTS_DIR, dest, ignore=shutil.ignore_patterns("README.md"))
    return dest


def patch_csv(exports_dir: Path, stem: str, fn: Callable[[Rows], Rows]) -> None:
    """Rewrite one export in the copy through fn(rows) -> rows. Quoting is not preserved; the renderer reads the
    files with csv.DictReader, which does not care."""
    path = exports_dir / f"{stem}.csv"
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        header = list(reader.fieldnames or [])
        rows = list(reader)
    rows = fn(rows)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(stem: str, exports_dir: Path = EXPORTS_DIR) -> Rows:
    with (exports_dir / f"{stem}.csv").open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def render_page(exports_dir: Path, tmp_path: Path) -> Path:
    """Write the page the renderer would write for these exports."""
    out = tmp_path / "preview.html"
    out.write_text(render_html(build_payload(exports_dir)), encoding="utf-8", newline="\n")
    return out


def dom(page: Path, fragment: str = "", width: int = 1280, height: int = 900, chrome: str | None = None) -> str:
    """The DOM Chrome produced for the page at this URL hash, as serialised HTML."""
    chrome = chrome or chrome_or_skip()
    # --no-sandbox because the test may run as root in a container; a throwaway profile so Chrome leaves nothing in /tmp
    with tempfile.TemporaryDirectory(prefix="hqbi-dom-") as profile:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={profile}", f"--window-size={width},{height}",
               "--virtual-time-budget=5000", "--dump-dom", page.resolve().as_uri() + fragment]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    assert result.returncode == 0, result.stderr[-400:]
    assert result.stdout.strip(), "Chrome produced no DOM"
    return result.stdout


def text_of(markup: str) -> str:
    """The visible text of a DOM dump: tags removed, entities decoded, whitespace collapsed."""
    without_scripts = re.sub(r"<(script|style)\b.*?</\1>", " ", markup, flags=re.S | re.I)
    plain = re.sub(r"<[^>]+>", " ", without_scripts)
    return re.sub(r"\s+", " ", html.unescape(plain)).strip()


def committed_page() -> Path:
    assert PREVIEW_PATH.exists(), "bi/preview/index.html is missing; run `make preview`"
    return PREVIEW_PATH


def render_error(markup: str) -> str | None:
    """The page's own error box, when its script threw; None when it rendered."""
    m = re.search(r'<pre class="err">(.*?)</pre>', markup, flags=re.S)
    return html.unescape(m.group(1)) if m else None


def with_actions(page: Path, script: str, tmp_path: Path) -> Path:
    """A copy of the page with one script appended after its own: it runs the actions (clicks, a hash change) before
    Chrome dumps the DOM and records location.hash in body.dataset.hash. The committed page is never touched."""
    src = page.read_text(encoding="utf-8")
    assert src.count("</body>") == 1
    tmp_path.mkdir(parents=True, exist_ok=True)
    out = tmp_path / f"{page.stem}-actions.html"
    tail = ("<script>try { " + script + " ; document.body.dataset.hash = location.hash; } "
            "catch (e) { document.body.dataset.actionError = String(e && e.stack || e); }</script>\n</body>")
    out.write_text(src.replace("</body>", tail), encoding="utf-8", newline="\n")
    return out

