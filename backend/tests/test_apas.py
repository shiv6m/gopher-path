from pathlib import Path

from gopher_path.apas import completed_codes, in_progress_codes, parse_courses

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
