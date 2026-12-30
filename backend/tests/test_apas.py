from pathlib import Path

import pytest

from gopher_path.apas import (
    completed_codes,
    in_progress_codes,
    parse_audit,
    parse_courses,
    parse_requirements,
    remaining_requirements,
)

from .pdf import make_pdf

SAMPLE = (Path(__file__).parent / "fixtures" / "apas_sample.txt").read_text()


def test_parse_courses_reads_every_course_line():
    courses = parse_courses(SAMPLE)
    assert [c["code"] for c in courses] == [
        "CSCI 1133", "CSCI 1933", "CSCI 2011", "CSCI 2041",
        "MATH 1271", "MATH 1272", "WRIT 1301", "PHYS 1301W",
    ]
    assert courses[2] == {
        "term": "FA24",
        "code": "CSCI 2011",
        "credits": 4.0,
        "grade": "B+",
        "title": "DISCRETE STRUCTURES OF COMPUTER SCIENCE",
    }


def test_select_from_lists_are_not_courses_taken():
    assert "CSCI 4041" not in {c["code"] for c in parse_courses(SAMPLE)}


def test_a_course_listed_under_two_requirements_counts_once():
    text = SAMPLE + "\n OK   CS ELECTIVES\n         FA23 CSCI1133   4.00  A    INTRO\n"
    assert [c["code"] for c in parse_courses(text)].count("CSCI 1133") == 1


def test_completed_skips_failed_withdrawn_and_in_progress():
    courses = parse_courses(SAMPLE)
    assert completed_codes(courses) == [
        "CSCI 1133", "CSCI 1933", "CSCI 2011", "MATH 1271", "WRIT 1301",
    ]
    assert in_progress_codes(courses) == ["CSCI 2041"]


def test_parse_requirements_reads_status_and_needs():
    reqs = parse_requirements(SAMPLE)
    assert [(r["name"], r["status"]) for r in reqs] == [
        ("LOWER DIVISION REQUIREMENTS", "NO"),
        ("UPPER DIVISION CORE", "NO"),
        ("WRITING INTENSIVE", "OK"),
        ("ELECTIVES", "NO"),
    ]
    assert reqs[0]["courses_needed"] == 1
    assert reqs[0]["select_from"] == ["MATH 1272", "MATH 1372", "MATH 1572H"]
    assert reqs[3]["credits_needed"] == 8.0
    assert reqs[3]["select_from"] == []


def test_remaining_requirements_drops_met_ones():
    remaining = remaining_requirements(SAMPLE)
    assert [r["name"] for r in remaining] == [
        "LOWER DIVISION REQUIREMENTS", "UPPER DIVISION CORE", "ELECTIVES",
    ]
    assert remaining[1] == {
        "name": "UPPER DIVISION CORE",
        "status": "NO",
        "courses_needed": 2,
        "credits_needed": None,
        "select_from": ["CSCI 4041", "CSCI 4061", "CSCI 4511W"],
    }


def test_parse_audit_reads_a_pdf():
    audit = parse_audit(make_pdf(SAMPLE.splitlines()))
    assert audit["completed"] == completed_codes(parse_courses(SAMPLE))
    assert audit["in_progress"] == ["CSCI 2041"]
    assert [r["name"] for r in audit["remaining"]] == [
        "LOWER DIVISION REQUIREMENTS", "UPPER DIVISION CORE", "ELECTIVES",
    ]


def test_parse_audit_rejects_non_pdfs():
    with pytest.raises(ValueError):
        parse_audit(b"not a pdf")
