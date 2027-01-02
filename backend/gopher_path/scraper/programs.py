"""Parse a rendered catalog program page (major, minor, certificate).

Program pages put the program name in an <h2>, the college on a
"TCSE - College of Science and Engineering" line, and each requirement
under its own <h3>/<h4> heading, followed by a rule like "Take 2 courses"
or "Take 8 or more credits" and the courses that count toward it.

Requirements use the same keys as apas.parse_requirements (name,
courses_needed, credits_needed, select_from) so audits and programs line up.
"""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

from ..prereqs import CODE_RE, normalize_code
from .parse import COLLEGE_RE

TAKE_RE = re.compile(r"\btake\s+(?P<count>\d+(?:\.\d+)?)\s+(?:or more\s+)?(?P<unit>courses?|credits?)\b", re.I)
KINDS = (
    (re.compile(r"\bminor\b", re.I), "minor"),
    (re.compile(r"\bcertificate\b", re.I), "certificate"),
    (re.compile(r"\bB\.?[A-Z]{1,3}\.?$|\bBachelor\b"), "major"),
)


def program_kind(name: str) -> str | None:
    for pattern, kind in KINDS:
        if pattern.search(name):
            return kind
    return None


def _courses_in(text: str) -> list[str]:
    return list(dict.fromkeys(normalize_code(s, n) for s, n in CODE_RE.findall(text)))


def parse_program_page(html: str, url: str | None = None) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    h2 = soup.find("h2")
    if not h2:
        return None
    name = " ".join(h2.get_text(" ").split())

    program: dict[str, Any] = {
        "name": name,
        "kind": program_kind(name),
        "college_code": None,
        "college": None,
        "catalog_url": url,
        "requirements": [],
    }
    for line in soup.get_text("\n").splitlines():
        if m := COLLEGE_RE.search(line.strip()):
            program["college_code"], program["college"] = m.group(1), m.group(2).strip()
            break

    for heading in soup.find_all(["h3", "h4"]):
        body: list[str] = []
        for sib in heading.find_next_siblings():
            if sib.name in ("h2", "h3", "h4"):
                break
            body.append(sib.get_text(" "))
        text = " ".join(body)
        courses = _courses_in(text)
        take = TAKE_RE.search(text)
        if not courses and not take:
            continue
        req: dict[str, Any] = {
            "name": " ".join(heading.get_text(" ").split()),
            "courses_needed": None,
            "credits_needed": None,
            "select_from": courses,
        }
        if take and take["unit"].lower().startswith("course"):
            req["courses_needed"] = int(float(take["count"]))
        elif take:
            req["credits_needed"] = float(take["count"])
        else:
            req["courses_needed"] = len(courses)  # no rule: every listed course is required
        program["requirements"].append(req)
    return program
