"""Parse the text of a UMN APAS degree audit.

The layout follows the APAS report as it reads once its PDF is turned into
text: course lines look like

    FA24 CSCI2011   4.00  B+   DISCRETE STRUCTURES

(term, course, credits, grade, title). The parser was written against a
hand-made sample in tests/fixtures; check it against a real audit.
"""

from __future__ import annotations

import io
import re
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .prereqs import normalize_code, parse_prereqs

COURSE_LINE_RE = re.compile(
    r"^\s*(?P<term>(?:FA|SP|SU)\d{2})\s+"
    r"(?P<subject>[A-Z]{2,5})\s?(?P<number>\d{4}[A-Z]?)\s+"
    r"(?P<credits>\d+(?:\.\d+)?)\s+"
    r"(?P<grade>IP|[A-Z][+-]?)\s+"
    r"(?P<title>.+?)\s*$",
    re.MULTILINE,
)

# " NO   UPPER DIVISION CORE": OK is met, NO is not, IP is met once
# in-progress courses finish
REQUIREMENT_RE = re.compile(r"^\s?(?P<status>OK|NO|IP)\s{2,}(?P<name>\S.*?)\s*$", re.MULTILINE)
NEEDS_RE = re.compile(r"NEEDS:\s*(?P<count>\d+(?:\.\d+)?)\s+(?P<unit>COURSES?|CREDITS?)")
SELECT_RE = re.compile(r"SELECT FROM:\s*(?P<codes>.+)")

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


def parse_requirements(text: str) -> list[dict[str, Any]]:
    """Each requirement's status and, if unmet, what it still needs."""
    headers = list(REQUIREMENT_RE.finditer(text))
    requirements = []
    for i, m in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        body = text[m.end():end]
        req: dict[str, Any] = {
            "name": m["name"],
            "status": m["status"],
            "courses_needed": None,
            "credits_needed": None,
            "select_from": [],
        }
        if needs := NEEDS_RE.search(body):
            if needs["unit"].startswith("COURSE"):
                req["courses_needed"] = int(float(needs["count"]))
            else:
                req["credits_needed"] = float(needs["count"])
        if select := SELECT_RE.search(body):
            groups = parse_prereqs(select["codes"].replace(",", " or "))
            req["select_from"] = groups[0] if groups else []
        requirements.append(req)
    return requirements


def remaining_requirements(text: str) -> list[dict[str, Any]]:
    return [r for r in parse_requirements(text) if r["status"] != "OK"]


def pdf_text(pdf: bytes) -> str:
    """Text of every page, keeping the column layout the regexes rely on.
    Works on bytes in memory: the PDF is never written to disk."""
    try:
        reader = PdfReader(io.BytesIO(pdf))
        return "\n".join(page.extract_text(extraction_mode="layout") for page in reader.pages)
    except PdfReadError as e:
        raise ValueError(f"not a readable PDF: {e}") from e


def parse_audit(pdf: bytes) -> dict[str, Any]:
    text = pdf_text(pdf)
    courses = parse_courses(text)
    return {
        "courses": courses,
        "completed": completed_codes(courses),
        "in_progress": in_progress_codes(courses),
        "remaining": remaining_requirements(text),
    }
