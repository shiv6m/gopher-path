from types import SimpleNamespace

import pytest

from gopher_path import tools


class FakeCursor:
    def __init__(self, results):
        self.results = results
        self.calls = []
        self.description = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        names, self._rows = self.results.pop(0)
        self.description = [SimpleNamespace(name=n) for n in names]

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


@pytest.fixture
def fake_db(monkeypatch):
    """Queue (column_names, rows) results; each execute() pops the next one."""
    cur = FakeCursor([])

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def cursor(self):
            return cur

    monkeypatch.setattr(tools, "connect", FakeConn)
    return cur


def test_similar_courses_excludes_itself_and_unembedded(fake_db):
    fake_db.results.append((["code", "title"], [("CSCI 5521", "Machine Learning Fundamentals")]))
    assert tools.similar_courses("csci5525", limit=3) == [
        {"code": "CSCI 5521", "title": "Machine Learning Fundamentals"}
    ]
    sql, params = fake_db.calls[0]
    assert params == {"code": "CSCI 5525", "limit": 3}
    assert "code <> %(code)s" in sql
    assert "embedding <=> src" in sql


def test_rrf_fuse_rewards_agreement_and_rank():
    assert tools.rrf_fuse(["A", "B", "C"], ["C", "A"]) == ["A", "C", "B"]
    assert tools.rrf_fuse([], ["X"]) == ["X"]


def test_search_courses_is_keyword_only_without_embedder(fake_db, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    fake_db.results.append((["code"], [("CSCI 4041",)]))
    assert tools.search_courses("algorithms", subject="csci") == [{"code": "CSCI 4041"}]
    assert len(fake_db.calls) == 1
    assert fake_db.calls[0][1]["subject"] == "CSCI"


def test_search_courses_fuses_keyword_and_vector_hits(fake_db):
    fake_db.results += [
        (["code"], [("CSCI 5521",), ("STAT 5401",)]),
        (["code"], [("CSCI 5525",), ("CSCI 5521",)]),
    ]
    seen = []

    def embed(texts):
        seen.extend(texts)
        return [[0.5, 0.25]]

    got = tools.search_courses("machine learning", limit=2, embed=embed)
    assert [r["code"] for r in got] == ["CSCI 5521", "CSCI 5525"]
    assert seen == ["machine learning"]
    vector_sql, params = fake_db.calls[1]
    assert "embedding <=> %(vec)s::vector" in vector_sql
    assert params["vec"] == "[0.5,0.25]"


def test_get_prereqs_returns_groups_raw_text_and_catalog_url(fake_db):
    fake_db.results += [
        (["group_no", "codes"], [(1, ["CSCI 2011", "MATH 2283"]), (2, ["CSCI 2041"])]),
        (["prereq_text", "catalog_url"], [("CSCI 2011 or MATH 2283, CSCI 2041", "https://cat/4041")]),
    ]
    assert tools.get_prereqs("csci 4041") == {
        "code": "CSCI 4041",
        "all_of_any": [["CSCI 2011", "MATH 2283"], ["CSCI 2041"]],
        "raw_text": "CSCI 2011 or MATH 2283, CSCI 2041",
        "catalog_url": "https://cat/4041",
    }


def test_get_prereqs_of_unknown_course_is_empty(fake_db):
    fake_db.results += [(["group_no", "codes"], []), (["prereq_text", "catalog_url"], [])]
    assert tools.get_prereqs("XYZ 9999") == {
        "code": "XYZ 9999", "all_of_any": [], "raw_text": None, "catalog_url": None}


def test_unlocks_returns_courses_with_catalog_urls(fake_db):
    fake_db.results.append((["code", "title", "catalog_url"],
                            [("CSCI 4041", "Algorithms and Data Structures", "https://cat/4041")]))
    assert tools.unlocks("csci2041") == [
        {"code": "CSCI 4041", "title": "Algorithms and Data Structures", "catalog_url": "https://cat/4041"}
    ]
    assert fake_db.calls[0][1] == ("CSCI 2041",)


def test_check_plan_flags_prereqs_not_done_in_an_earlier_term(monkeypatch):
    prereqs = {
        "CSCI 1933": [["CSCI 1133"]],
        "CSCI 4041": [["CSCI 2011", "MATH 2283"], ["CSCI 1933"]],
    }
    monkeypatch.setattr(tools, "get_prereqs", lambda code: {
        "code": tools.normalize(code), "all_of_any": prereqs.get(tools.normalize(code), []),
        "raw_text": "see catalog", "catalog_url": f"https://cat/{code[-4:]}"})
    got = tools.check_plan([["CSCI 2011"], ["CSCI 1933", "CSCI 4041"]], completed=["csci1133"])
    assert got == {"ok": False, "problems": [{
        "semester": 2, "course": "CSCI 4041", "missing_one_of": ["CSCI 1933"],
        "catalog_text": "see catalog", "catalog_url": "https://cat/4041"}]}
    assert tools.check_plan([["CSCI 1933", "CSCI 2011"], ["CSCI 4041"]], ["CSCI 1133"])["ok"]


def test_save_courses_stores_the_list_under_a_random_id(fake_db):
    fake_db.results.append(([], []))
    courses = [{"term": "FA24", "code": "CSCI 2011", "credits": 4.0, "grade": "B+"}]
    saved_id = tools.save_courses(courses)

    sql, (stored_id, stored) = fake_db.calls[0]
    assert sql.startswith("INSERT INTO saved_courses")
    assert stored_id == saved_id and len(saved_id) >= 20
    assert stored.obj == courses
    fake_db.results.append(([], []))
    assert tools.save_courses(courses) != saved_id


def test_get_saved_courses_returns_none_for_unknown_ids(fake_db):
    courses = [{"code": "CSCI 2011"}]
    fake_db.results += [(["courses"], [(courses,)]), (["courses"], [])]
    assert tools.get_saved_courses("abc") == courses
    assert tools.get_saved_courses("nope") is None


def test_save_plan_stores_semesters_and_completed(fake_db):
    fake_db.results.append(([], []))
    plan_id = tools.save_plan([["CSCI 1133"], ["CSCI 1933"]], ["MATH 1271"])

    sql, (stored_id, semesters, completed) = fake_db.calls[0]
    assert sql.startswith("INSERT INTO saved_plans")
    assert stored_id == plan_id and len(plan_id) >= 20
    assert semesters.obj == [["CSCI 1133"], ["CSCI 1933"]]
    assert completed.obj == ["MATH 1271"]


def test_get_plan_returns_none_for_unknown_ids(fake_db):
    fake_db.results += [(["semesters", "completed"], [([["CSCI 1133"]], [])]), (["semesters", "completed"], [])]
    assert tools.get_plan("abc") == {"semesters": [["CSCI 1133"]], "completed": []}
    assert tools.get_plan("nope") is None
