import json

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
