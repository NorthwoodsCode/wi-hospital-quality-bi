"""The index ranges the walkthrough and the README quote for the numbered artefacts (method rules M, deviations D,
numbered tests T) end at the highest id each log holds, so a new deviation, rule or test cannot leave the prose
stale. Only ranges that start at 1 are index ranges; a partial range such as "D67 to D69" is prose and is not checked.
"""

from __future__ import annotations

import re

from hqbi.config import REPO_ROOT


def _highest_ids() -> dict[str, int]:
    deviations = (REPO_ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
    methodology = (REPO_ROOT / "docs" / "METHODOLOGY.md").read_text(encoding="utf-8")
    return {
        "D": max(int(n) for n in re.findall(r"^\| D(\d{2}) \|", deviations, flags=re.M)),
        "M": max(int(n) for n in re.findall(r"^#+ .*\(M(\d{1,2})\)", methodology, flags=re.M)),
        "T": max(int(p.name[6:8]) for p in (REPO_ROOT / "tests").glob("test_t[0-9][0-9]_*.py")),
        "Q": max(int(p.name[1:3]) for p in (REPO_ROOT / "sql" / "queries").glob("Q[0-9][0-9]_*.sql")),
    }


def test_index_ranges_in_the_walkthrough_and_readme_end_at_the_highest_id():
    """WALKTHROUGH's index table ('| M1 to Mn |', '| D01 to Dn |', '| T1 to Tn |') and the README skills row
    ('tests T1 to Tn in') end at the highest id; prose such as 'T1 to T14 are the BUILD_SPEC tests' is not an index."""
    highest = _highest_ids()
    assert highest["D"] >= 73 and highest["M"] >= 12 and highest["T"] >= 20, highest
    walkthrough = (REPO_ROOT / "docs" / "WALKTHROUGH.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([DMT])0?1 to \1(\d{1,2}) \|", walkthrough, flags=re.M)
    assert sorted(label for label, _ in rows) == ["D", "M", "T"], f"index table rows found: {rows}"
    for label, hi in rows:
        assert int(hi) == highest[label], f"WALKTHROUGH index quotes {label}1 to {label}{hi}, but the highest {label} id is {highest[label]}"
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    tests_quoted = re.findall(r"\btests T1 to T(\d{1,2}) in\b", readme)
    assert len(tests_quoted) == 1, "README should quote the test range once, in the skills table"
    assert int(tests_quoted[0]) == highest["T"], f"README quotes tests T1 to T{tests_quoted[0]}, but the highest test is T{highest['T']}"


NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}


def test_media_pages_quote_the_current_ranges_and_adr_count():
    """The architecture slide and the social card (docs/media/) quote the same ranges; their PNGs are rendered
    from them, so a stale range here means a stale picture (re-run `make media` after fixing the page)."""
    highest = _highest_ids()
    adr_count = len(list((REPO_ROOT / "docs" / "adr").glob("[0-9][0-9][0-9][0-9]-*.md")))
    for page in ("architecture.html", "social-preview.html"):
        text = (REPO_ROOT / "docs" / "media" / page).read_text(encoding="utf-8")
        seen = 0
        for label, top in highest.items():
            for hi in re.findall(rf"\b{label}0?1 to {label}(\d{{1,2}})\b", text):
                seen += 1
                assert int(hi) == top, f"docs/media/{page} quotes {label}1 to {label}{hi}, but the highest {label} id is {top}; fix it and re-run make media"
        assert seen > 0, f"docs/media/{page} quotes no range; the test expects at least one"
        if "ADRs" in text:
            assert f"{NUMBER_WORDS[adr_count]} ADRs" in text, f"docs/media/{page} should say '{NUMBER_WORDS[adr_count]} ADRs'; re-run make media after fixing it"
    arch = (REPO_ROOT / "docs" / "media" / "architecture.html").read_text(encoding="utf-8")
    assert all(re.search(rf"\b{label}0?1 to {label}\d", arch) for label in highest), "the slide should quote every range (M, D, T, Q)"
