"""Parse a rendered UMN Twin Cities catalog course page into a Course dict.

Course pages on umtc.catalog.prod.coursedog.com look like:

    <h2>CSCI 4041 - Algorithms and Data Structures (4 Cr.) ...</h2>
    <a>Computer Science & Engineering (11108)</a> • TCSE - College of Science and Engineering
    <h3>Course description</h3> <div>...</div>
    <h3>Minimum credits</h3> <div>4</div>
    <h3>Typically offered term(s)</h3> <div>Every Fall & Spring</div>

Every field is an <h3> label followed by its value, so we read label -> value
pairs generically and then map the labels we care about.
"""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from ..prereqs import extract_prereq_text, parse_prereqs

TITLE_RE = re.compile(
    r"^(?P<subject>[A-Z]{2,5})\s?(?P<number>\d{4}[A-Z]?)\s*-\s*(?P<title>.+?)\s*\((?P<credits>[\d.\-\s]+)\s*Cr\.?\)\s*(?P<tags>.*)$"
)
COLLEGE_RE = re.compile(r"\b(TC[A-Z]{1,4})\s*-\s*(.+)$")

LABELS = {
    "course description": "description",
    "minimum credits": "credits_min",
    "maximum credits": "credits_max",
    "is this course repeatable?": "repeatable",
    "grading basis": "grading_basis",
    "course components": "components",
    "credit will not be granted if credit has been received for:": "exclusions",
    "this course fulfills the following liberal education requirement(s)": "lib_ed",
    "fulfills the writing intensive requirement?": "writing_intensive",
    "typically offered term(s)": "typically_offered",
    "prerequisites": "prereq_text",
    "prerequisite(s)": "prereq_text",
    "requisites": "prereq_text",
    "course prerequisites": "prereq_text",
}


def _value_after(h3: Tag) -> str:
    """Text between this <h3> and the next <h3>."""
    parts: list[str] = []
    own = set(map(id, h3.descendants))
    for sib in h3.next_elements:
        if id(sib) in own:
            continue  # the label's own text
        if isinstance(sib, Tag) and sib.name == "h3":
            break
        if isinstance(sib, str):
            t = sib.strip()
            if t and (not parts or parts[-1] != t):
                parts.append(t)
    return "\n".join(parts).strip()


def _num(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None


def parse_course_page(html: str, url: str | None = None) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")

    heading = None
    for h2 in soup.find_all("h2"):
        text = " ".join(h2.get_text(" ").split())
        m = TITLE_RE.match(text)
        if m:
            heading = m
            break
    if not heading:
        return None

    course: dict[str, Any] = {
        "subject": heading["subject"],
        "number": heading["number"],
        "code": f'{heading["subject"]} {heading["number"]}',
        "title": heading["title"].strip(),
        "tags": heading["tags"].strip() or None,
        "catalog_url": url,
    }

    # Department / college line sits right under the title.
    page_text = soup.get_text("\n")
    for line in page_text.splitlines():
        m = COLLEGE_RE.search(line.strip())
        if m:
            course["college_code"], course["college"] = m.group(1), m.group(2).strip()
            break
    dept_link = soup.find("a", string=re.compile(r"\(\d{3,}\)\s*$"))
    if dept_link:
        course["department"] = re.sub(r"\s*\(\d+\)\s*$", "", dept_link.get_text(strip=True))

    for h3 in soup.find_all("h3"):
        label = " ".join(h3.get_text(" ").split()).lower()
        key = LABELS.get(label)
        if not key:
            continue
        course[key] = _value_after(h3) or None

    course["credits_min"] = _num(course.get("credits_min")) or _num(heading["credits"])
    course["credits_max"] = _num(course.get("credits_max")) or course["credits_min"]
    wi = (course.get("writing_intensive") or "").strip().lower()
    course["writing_intensive"] = wi.startswith("y") or course["number"].endswith("W")
    if course.get("lib_ed"):
        course["lib_ed"] = [x.strip() for x in course["lib_ed"].split("\n") if x.strip()]
    else:
        course["lib_ed"] = []

    if not course.get("prereq_text"):
        course["prereq_text"] = extract_prereq_text(course.get("description"))
    course["prereq_groups"] = parse_prereqs(course.get("prereq_text"), course["subject"])
    return course
