"""Parse the text of a UMN APAS degree audit.

The layout follows the APAS report as it reads once its PDF is turned into
text: course lines look like

    FA24 CSCI2011   4.00  B+   DISCRETE STRUCTURES

(term, course, credits, grade, title). The parser was written against a
hand-made sample in tests/fixtures; check it against a real audit.
"""

from __future__ import annotations

import re
from typing import Any

from .prereqs import normalize_code

COURSE_LINE_RE = re.compile(
    r"^\s*(?P<term>(?:FA|SP|SU)\d{2})\s+"
    r"(?P<subject>[A-Z]{2,5})\s?(?P<number>\d{4}[A-Z]?)\s+"
    r"(?P<credits>\d+(?:\.\d+)?)\s+"
    r"(?P<grade>IP|[A-Z][+-]?)\s+"
    r"(?P<title>.+?)\s*$",
    re.MULTILINE,
)

IN_PROGRESS = "IP"
# grades that don't earn the course: failed, no credit, withdrawn, incomplete
NOT_EARNED = {"F", "N", "W", "I", "E"}


def parse_courses(text: str) -> list[dict[str, Any]]:
    """Every course line in the audit, once each, in the order listed."""
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for m in COURSE_LINE_RE.finditer(text):
        code = normalize_code(m["subject"], m["number"])
        key = (m["term"], code)
        if key not in seen:
            seen[key] = {
                "term": m["term"],
                "code": code,
                "credits": float(m["credits"]),
                "grade": m["grade"],
                "title": m["title"],
            }
    return list(seen.values())


def completed_codes(courses: list[dict[str, Any]]) -> list[str]:
    """Codes of courses passed, ready to pass to check_plan as `completed`."""
    done = [c["code"] for c in courses if c["grade"] not in NOT_EARNED | {IN_PROGRESS}]
    return list(dict.fromkeys(done))


def in_progress_codes(courses: list[dict[str, Any]]) -> list[str]:
    return list(dict.fromkeys(c["code"] for c in courses if c["grade"] == IN_PROGRESS))
