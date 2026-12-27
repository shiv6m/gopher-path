"""Turn free-text prerequisite strings into structured course requirements.

UMN writes prereqs as prose, e.g.
    "Prereq: (CSCI 2011 or CSCI 2033), CSCI 2041; or instructor consent"

We model a prereq as an AND of OR-groups:
    [["CSCI 2011", "CSCI 2033"], ["CSCI 2041"]]
meaning (2011 OR 2033) AND 2041.

This is deliberately conservative: anything we can't parse stays in the raw
text, and the UI always shows that raw text next to the parsed version.
"""

from __future__ import annotations

import re

# "3000-level" names a course level, not a course
NOT_LEVEL = r"(?![-\s]?(?i:level)\b)"
# "CSCI 2041", "CSCI 2041W", "CSci 2041", "MATH 1271H"
CODE_RE = re.compile(r"\b([A-Z][A-Za-z]{1,4})\s?(\d{4}[A-Z]?)\b" + NOT_LEVEL)
# A bare number that inherits the previous subject: "CSCI 2011 or 2033"
BARE_NUM_RE = re.compile(r"(?<![A-Za-z\d])(\d{4}[A-Z]?)\b" + NOT_LEVEL)

PREREQ_LABEL_RE = re.compile(
    r"(?:^|[\s.;])(?:prereq(?:uisite)?s?|pre-?req)\s*[:.-]?\s*(.+)$",
    re.IGNORECASE | re.DOTALL,
)

# Words that are not subjects even though they look like "Word 1234"
NOT_SUBJECTS = {"Fall", "Spring", "Summer", "Year", "Since", "After", "Before"}


def normalize_code(subject: str, number: str) -> str:
    return f"{subject.upper()} {number.upper()}"


def extract_prereq_text(description: str | None) -> str | None:
    """Pull the 'Prereq: ...' tail out of a course description, if present."""
    if not description:
        return None
    m = PREREQ_LABEL_RE.search(description)
    if not m:
        return None
    text = m.group(1).strip().rstrip(".")
    return text or None


def _codes_in(chunk: str, last_subject: str | None) -> tuple[list[str], str | None]:
    """Find course codes in a chunk, letting bare numbers inherit a subject."""
    found: list[tuple[int, str]] = []
    covered: list[tuple[int, int]] = []
    for m in CODE_RE.finditer(chunk):
        subj, num = m.group(1), m.group(2)
        if subj.capitalize() in NOT_SUBJECTS:
            continue
        found.append((m.start(), normalize_code(subj, num)))
        covered.append(m.span())

    for m in BARE_NUM_RE.finditer(chunk):
        if any(a <= m.start() < b for a, b in covered):
            continue
        # subject = nearest full code before this number, else carried-over subject
        prior = [c for pos, c in found if pos < m.start()]
        subj = prior[-1].split()[0] if prior else last_subject
        if subj:
            found.append((m.start(), normalize_code(subj, m.group(1))))

    found.sort()
    codes = [c for _, c in found]
    new_last = codes[-1].split()[0] if codes else last_subject
    return codes, new_last


def parse_prereqs(text: str | None, default_subject: str | None = None) -> list[list[str]]:
    """Parse prereq prose into AND-of-OR groups of course codes.

    Rules (simple on purpose):
      * ';' and ',' and ' and ' separate AND-groups
      * ' or ' / '/' inside a group are alternatives
      * parentheses and square brackets keep their contents in one group
      * a trailing '; or instructor consent' style clause is dropped
      * a leading bare number ("2041 or 2021") takes default_subject, which is
        the course's own subject: catalog pages often omit it
    """
    if not text:
        return []

    # Drop "or consent"/"or instructor permission" escape hatches.
    text = re.sub(
        r"[;,]?\s*or\s+(?:instr(?:uctor)?|dept|department)?\s*(?:consent|permission|approval)\b.*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    # Split on top-level AND separators (ignore separators inside parentheses).
    groups_raw: list[str] = []
    depth, buf = 0, []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if depth == 0 and (ch in ",;" or text[i : i + 5].lower() == " and "):
            groups_raw.append("".join(buf))
            buf = []
            i += 5 if ch not in ",;" else 1
            continue
        buf.append(ch)
        i += 1
    groups_raw.append("".join(buf))

    groups: list[list[str]] = []
    last_subject = default_subject.upper() if default_subject else None
    for raw in groups_raw:
        raw = raw.strip(" ()[]")
        if not raw:
            continue
        codes, last_subject = _codes_in(raw, last_subject)
        if not codes:
            continue
        # "or" alternatives within the group; dedupe, keep order
        seen: list[str] = []
        for c in codes:
            if c not in seen:
                seen.append(c)
        # A group of bare alternatives that was really "or"-joined at top level
        # (e.g. "CSCI 1133 or CSCI 1103") is already one group here.
        groups.append(seen)

    # Merge groups that are joined by a top-level "or": "A, B; or C" is rare,
    # so we only handle the common "X or Y" which never got split.
    return groups


def all_codes(groups: list[list[str]]) -> set[str]:
    return {c for g in groups for c in g}
