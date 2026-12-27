import pytest

from gopher_path.prereqs import extract_prereq_text, parse_prereqs


@pytest.mark.parametrize(
    "text, expected",
    [
        ("CSCI 2041", [["CSCI 2041"]]),
        ("CSCI 1133 or CSCI 1103", [["CSCI 1133", "CSCI 1103"]]),
        ("CSCI 2011 or 2033", [["CSCI 2011", "CSCI 2033"]]),
        ("(CSCI 2011 or MATH 2283), CSCI 2041", [["CSCI 2011", "MATH 2283"], ["CSCI 2041"]]),
        ("[CSCI 2011 or MATH 2283], CSCI 2041", [["CSCI 2011", "MATH 2283"], ["CSCI 2041"]]),
        ("MATH 1271; MATH 1272", [["MATH 1271"], ["MATH 1272"]]),
        ("MATH 1271 or MATH 1371; MATH 1371 or MATH 1271", [["MATH 1271", "MATH 1371"]]),
        ("CSCI 2021 and CSCI 2041", [["CSCI 2021"], ["CSCI 2041"]]),
        ("CSCI 4041; or instructor consent", [["CSCI 4041"]]),
        ("CSci 1913", [["CSCI 1913"]]),
        ("CSCI 2011, CSCI 2041; or CSCI 2033", [["CSCI 2011", "CSCI 2033"], ["CSCI 2041", "CSCI 2033"]]),
        ("CSCI 2041; or junior standing", [["CSCI 2041"]]),
        ("CSCI 2041; or CSCI 2041, CSCI 4041", [["CSCI 2041"]]),
        ("MATH 1271, MATH 1271 or MATH 1371", [["MATH 1271"]]),
        ("MATH 1271; MATH 1271", [["MATH 1271"]]),
        ("CSCI 2041, any 3000-level CSCI course", [["CSCI 2041"]]),
        ("two 4000 Level MATH courses or MATH 2283", [["MATH 2283"]]),
        ("Junior standing", []),
        (None, []),
    ],
)
def test_parse_prereqs(text, expected):
    assert parse_prereqs(text) == expected


def test_bare_numbers_take_default_subject():
    assert parse_prereqs("2041 or 2021, MATH 1272", "csci") == [
        ["CSCI 2041", "CSCI 2021"],
        ["MATH 1272"],
    ]
    assert parse_prereqs("2041") == []


def test_extract_prereq_text():
    d = "Intro to systems. Prereq: CSCI 2021, CSCI 2041."
    assert extract_prereq_text(d) == "CSCI 2021, CSCI 2041"
    assert extract_prereq_text("No requirements listed.") is None
