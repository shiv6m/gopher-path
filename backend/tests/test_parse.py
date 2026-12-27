from pathlib import Path

from gopher_path.scraper.parse import parse_course_page

FIXTURES = Path(__file__).parent / "fixtures"


def test_parses_real_catalog_page():
    html = (FIXTURES / "aas_3211w.html").read_text()
    c = parse_course_page(html, url="https://umtc.catalog.prod.coursedog.com/courses/8162561")

    assert c is not None
    assert c["code"] == "AAS 3211W"
    assert c["subject"] == "AAS"
    assert c["number"] == "3211W"
    assert c["title"] == "Race & Racism in the U.S."
    assert c["credits_min"] == 3 and c["credits_max"] == 3
    assert c["college_code"] == "TCLA"
    assert c["college"] == "College of Liberal Arts"
    assert c["department"] == "Global Studies Department"
    assert c["writing_intensive"] is True
    assert c["lib_ed"] == ["Race, Power, and Justice in the United States"]
    assert c["typically_offered"] == "Every Fall & Spring"
    assert c["description"].startswith("We live in a society")
    assert c["prereq_groups"] == []


def test_prereq_pulled_from_description():
    html = """
    <h2>CSCI 4041 - Algorithms and Data Structures (4 Cr.)</h2>
    <span>TCSE - College of Science and Engineering</span>
    <h3>Course description</h3><div>Rigorous analysis of algorithms.
    Prereq: (CSCI 2011 or MATH 2283), CSCI 2041</div>
    <h3>Minimum credits</h3><div>4</div>
    """
    c = parse_course_page(html)
    assert c["code"] == "CSCI 4041"
    assert c["college_code"] == "TCSE"
    assert c["prereq_text"] == "(CSCI 2011 or MATH 2283), CSCI 2041"
    assert c["prereq_groups"] == [["CSCI 2011", "MATH 2283"], ["CSCI 2041"]]


def test_non_course_page_returns_none():
    assert parse_course_page("<h2>Programs</h2>") is None


def test_bare_prereq_numbers_use_course_subject():
    html = """
    <h2>CSCI 4061 - Introduction to Operating Systems (4 Cr.)</h2>
    <h3>Prerequisites</h3><div>2021 or EE 2361, CSCI 2041</div>
    """
    c = parse_course_page(html)
    assert c["prereq_groups"] == [["CSCI 2021", "EE 2361"], ["CSCI 2041"]]
