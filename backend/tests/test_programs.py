from pathlib import Path

from gopher_path.scraper.programs import parse_program_page, program_kind

SAMPLE = (Path(__file__).parent / "fixtures" / "program_sample.html").read_text()


def test_parses_program_header():
    p = parse_program_page(SAMPLE, url="https://example.test/programs/1")
    assert p["name"] == "Computer Science B.S."
    assert p["kind"] == "major"
    assert p["college_code"] == "TCSE"
    assert p["college"] == "College of Science and Engineering"
    assert p["catalog_url"] == "https://example.test/programs/1"


def test_each_requirement_keeps_its_rule_and_courses():
    reqs = {r["name"]: r for r in parse_program_page(SAMPLE)["requirements"]}
    assert list(reqs) == ["Mathematics", "Lower Division Core", "Systems Elective", "Upper Division Electives"]
    assert reqs["Lower Division Core"] == {
        "name": "Lower Division Core",
        "courses_needed": 3,
        "credits_needed": None,
        "select_from": ["CSCI 1133", "CSCI 1933", "CSCI 2011"],
    }
    assert reqs["Systems Elective"]["courses_needed"] == 1
    assert reqs["Systems Elective"]["select_from"] == ["CSCI 4061", "CSCI 5103"]
    assert reqs["Upper Division Electives"]["credits_needed"] == 8.0
    assert reqs["Upper Division Electives"]["courses_needed"] is None


def test_sections_without_courses_or_rules_are_skipped():
    names = [r["name"] for r in parse_program_page(SAMPLE)["requirements"]]
    assert "Program description" not in names


def test_program_kind():
    assert program_kind("Psychology B.A.") == "major"
    assert program_kind("Computer Science Minor") == "minor"
    assert program_kind("Geographic Information Science Certificate") == "certificate"
    assert program_kind("Nursing BSN") == "major"
    assert program_kind("Biology Honors") is None


def test_page_without_heading_is_not_a_program():
    assert parse_program_page("<html><body><p>nothing</p></body></html>") is None
