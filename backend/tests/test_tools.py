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
