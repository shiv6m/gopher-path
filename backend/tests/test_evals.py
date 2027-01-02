import json

import pytest

from gopher_path import evals


def test_score_needs_every_expected_course_and_no_rejected_one():
    case = {"question": "q", "college": "CSE", "expect": ["CSCI 2011", "MATH 1271"], "reject": ["CSCI 1933"]}
    assert evals.score("Take CSCI 2011 and MATH 1271.", case)["passed"]

    r = evals.score("Take CSCI 2011 and CSCI 1933.", case)
    assert not r["passed"]
    assert r["missing"] == ["MATH 1271"]
    assert r["wrong"] == ["CSCI 1933"]


def test_score_reads_codes_written_without_a_space():
    assert evals.score("You need CSCI2011.", {"question": "q", "expect": ["CSCI 2011"]})["passed"]


def test_run_reports_accuracy_over_all_cases(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text("\n".join(json.dumps(c) for c in [
        {"question": "prereqs for CSCI 4041?", "expect": ["CSCI 2011"]},
        {"question": "what comes after PSY 1001?", "expect": ["PSY 3001W"]},
    ]) + "\n\n")
    answers = {"prereqs for CSCI 4041?": "CSCI 2011 first.", "what comes after PSY 1001?": "Try PSY 2801."}

    report = evals.run(evals.load_cases(path), answers.__getitem__)

    assert (report["passed"], report["total"], report["accuracy"]) == (1, 2, 0.5)
    assert report["results"][1]["missing"] == ["PSY 3001W"]


def test_run_with_no_cases():
    assert evals.run([], lambda q: "")["accuracy"] is None


def test_record_appends_accuracy_per_college(tmp_path):
    cases = [
        {"question": "a", "college": "CSE", "expect": ["CSCI 2011"]},
        {"question": "b", "college": "CSE", "expect": ["CSCI 4041"]},
        {"question": "c", "college": "CLA", "expect": ["PSY 1001"]},
        {"question": "d", "expect": []},
    ]
    answers = {"a": "CSCI 2011", "b": "nothing", "c": "PSY 1001", "d": ""}
    report = evals.run(cases, answers.__getitem__)
    path = tmp_path / "evals" / "history.jsonl"
    now = evals.datetime(2027, 1, 1, tzinfo=evals.timezone.utc)

    evals.record(report, path, now)
    evals.record(report, path, now)

    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(lines) == 2
    assert lines[0] == {"at": "2027-01-01T00:00:00+00:00", "passed": 3, "total": 4, "accuracy": 0.75,
                        "by_college": {"CLA": 1.0, "CSE": 0.5, "unknown": 1.0}}


def test_below_fails_low_accuracy_and_empty_runs():
    assert evals.below({"accuracy": 0.7}, 0.8)
    assert not evals.below({"accuracy": 0.8}, 0.8)
    assert evals.below({"accuracy": None}, 0.0)


def test_main_exits_nonzero_under_min_accuracy(tmp_path, monkeypatch):
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps({"question": "a", "expect": ["CSCI 2011"]}) + "\n")
    real_run = evals.run
    monkeypatch.setattr(evals, "run", lambda cases: real_run(cases, lambda q: "nothing"))

    monkeypatch.setattr("sys.argv", ["evals", str(path), "--min-accuracy", "0.5"])
    with pytest.raises(SystemExit) as exc:
        evals.main()
    assert "below --min-accuracy" in str(exc.value.code)

    monkeypatch.setattr("sys.argv", ["evals", str(path), "--min-accuracy", "0"])
    evals.main()


@pytest.mark.parametrize("line, problem", [
    ('{"expect": ["CSCI 2011"]}', "non-empty \"question\""),
    ('{"question": "q", "expect": "CSCI 2011"}', "must be a list"),
    ('{"question": "q", "expect": ["CSCI2011"]}', "not course codes"),
    ('{"question": "q", "reject": ["csci 1933"]}', "not course codes"),
    ('["q"]', "not a JSON object"),
    ('{"question": "q",', "invalid JSON"),
])
def test_load_cases_names_the_bad_line(tmp_path, line, problem):
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps({"question": "ok", "expect": ["PSY 3001W"]}) + "\n\n" + line + "\n")
    with pytest.raises(ValueError, match=f"cases.jsonl:3: .*{problem}"):
        evals.load_cases(path)
