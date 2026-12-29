"""docs/media/: each hand-written page has its rendered PNG beside it at the size `hqbi media` fixes, references
only files that exist in the repository (no network), and carries none of the judgement words (C3). The bytes of a
render differ between machines (fonts), so the PNG is checked for size, not content."""

from __future__ import annotations

import re
import struct

from hqbi.config import REPO_ROOT
from hqbi.preview import MEDIA, MEDIA_DIR

BANNED = ("worst", "bad", "failing", "best", "strong", "weak", "poor", "good", "worse", "better")


def _png_size(path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    return struct.unpack(">II", head[16:24])


def test_media_pngs_exist_at_their_fixed_sizes():
    for name, width, height in MEDIA:
        html, png = MEDIA_DIR / f"{name}.html", MEDIA_DIR / f"{name}.png"
        assert html.exists(), f"{html} is missing"
        assert png.exists(), f"{png} is missing; run `make media`"
        assert _png_size(png) == (width, height), f"{png} is not {width}x{height}"


REFERENCE = re.compile(r"""\b(?:src|href|srcset)\s*=\s*["']?([^"'\s>]+)|url\(\s*["']?([^"')\s]+)|@import\s+["']([^"']+)""", flags=re.I)


def test_media_pages_reference_only_repo_files_and_stay_neutral():
    for name, _, _ in MEDIA:
        text = (MEDIA_DIR / f"{name}.html").read_text(encoding="utf-8")
        refs = [next(g for g in m.groups() if g) for m in REFERENCE.finditer(text)]
        for ref in refs:
            assert not re.match(r"^(?:[a-z][a-z0-9+.-]*:|//)", ref, flags=re.I), f"{name}.html loads {ref}: a scheme or a protocol-relative URL, not a file in the repository"
            target = (MEDIA_DIR / ref).resolve()
            assert target.is_relative_to(REPO_ROOT) and target.is_file(), f"{name}.html references {ref}, which is not a file in the repository"
        hits = [w for w in BANNED if re.search(rf"\b{w}\b", text, flags=re.I)]
        assert not hits, f"{name}.html uses {hits} (C3)"


def test_media_reference_scan_sees_every_way_a_page_can_load_something():
    found = [next(g for g in m.groups() if g) for m in REFERENCE.finditer(
        "<img src=a.png> <link href='b.css'> <img srcset=\"c.png 2x\"> <style>body{background:url(//h/d.png)} @import \"e.css\";</style>")]
    assert found == ["a.png", "b.css", "c.png", "//h/d.png", "e.css"]
