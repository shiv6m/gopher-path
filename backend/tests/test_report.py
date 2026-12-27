import json

from gopher_path.scraper.report import load_courses, prereq_coverage

COURSES = [
    {"code": "CSCI 4041", "prereq_text": "CSCI 2041", "prereq_groups": [["CSCI 2041"]]},
    {"code": "CSCI 5801", "prereq_text": "Senior standing", "prereq_groups": []},
    {"code": "AAS 3211W", "prereq_text": None, "prereq_groups": []},
]


def test_prereq_coverage_counts_only_courses_with_text():
    r = prereq_coverage(COURSES)
    assert r["with_prereq_text"] == 2
    assert r["parsed"] == 1
    assert r["coverage"] == 0.5
    assert r["unparsed"] == [{"code": "CSCI 5801", "prereq_text": "Senior standing"}]


def test_prereq_coverage_empty():
    assert prereq_coverage([])["coverage"] is None


def test_load_courses_skips_blank_lines(tmp_path):
    f = tmp_path / "courses.jsonl"
    f.write_text(json.dumps(COURSES[0]) + "\n\n" + json.dumps(COURSES[1]) + "\n")
    assert [c["code"] for c in load_courses(f)] == ["CSCI 4041", "CSCI 5801"]
