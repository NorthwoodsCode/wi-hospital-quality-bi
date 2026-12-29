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
