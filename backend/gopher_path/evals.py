"""Run advising questions with known answers through the agent and score them.

Each line of the cases file is a JSON object:
    {"question": "...", "college": "CSE", "expect": ["CSCI 2011"], "reject": ["CSCI 1933"]}
A case passes when the answer names every course in `expect` and none in `reject`.

Usage:
    OPENAI_API_KEY=... python -m gopher_path.evals evals/cases.jsonl
    OPENAI_API_KEY=... python -m gopher_path.evals evals/cases.jsonl --history evals/history.jsonl
    OPENAI_API_KEY=... python -m gopher_path.evals evals/cases.jsonl --min-accuracy 0.8  # exits 1 below 80%
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import agent

Ask = Callable[[str], str]


def check_case(case: Any) -> str | None:
    """Why a case is malformed, or None when it is fine."""
    if not isinstance(case, dict):
        return "not a JSON object"
    if not isinstance(case.get("question"), str) or not case["question"].strip():
        return "needs a non-empty \"question\""
    for key in ("expect", "reject"):
        codes = case.get(key, [])
        if not isinstance(codes, list):
            return f"\"{key}\" must be a list"
        bad = [c for c in codes if not isinstance(c, str) or mentioned_codes(c) != {c}]
        if bad:
            return f"\"{key}\" has entries that are not course codes like \"CSCI 2011\": {bad}"
    return None


def load_cases(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL cases file, failing on the first malformed line so typos never score as misses."""
    cases = []
    with path.open() as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{n}: invalid JSON: {e.msg}") from None
            if problem := check_case(case):
                raise ValueError(f"{path}:{n}: {problem}")
            cases.append(case)
    return cases


def mentioned_codes(answer: str) -> set[str]:
    return {f"{subject} {number}" for subject, number in agent._COURSE_CODE.findall(answer)}


def score(answer: str, case: dict[str, Any]) -> dict[str, Any]:
    codes = mentioned_codes(answer)
    missing = [c for c in case.get("expect", []) if c not in codes]
    wrong = [c for c in case.get("reject", []) if c in codes]
    return {"question": case["question"], "college": case.get("college"),
            "passed": not missing and not wrong, "missing": missing, "wrong": wrong}


def ask_agent(question: str) -> str:
    return agent.chat([{"role": "user", "content": question}])[-1]["content"]


def run(cases: list[dict[str, Any]], ask: Ask = ask_agent) -> dict[str, Any]:
    results = [score(ask(c["question"]), c) for c in cases]
    passed = sum(r["passed"] for r in results)
    return {"passed": passed, "total": len(results),
            "accuracy": passed / len(results) if results else None, "results": results}


def by_college(results: list[dict[str, Any]]) -> dict[str, float]:
    tally: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        tally[r["college"] or "unknown"].append(r["passed"])
    return {college: sum(p) / len(p) for college, p in sorted(tally.items())}


def record(report: dict[str, Any], path: Path, now: datetime | None = None) -> dict[str, Any]:
    """Append one line of accuracy numbers to a JSONL history, to track them over time."""
    entry = {"at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
             "passed": report["passed"], "total": report["total"], "accuracy": report["accuracy"],
             "by_college": by_college(report["results"])}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def below(report: dict[str, Any], minimum: float) -> bool:
    """True when a run should fail CI: no cases at all, or accuracy under `minimum`."""
    return report["accuracy"] is None or report["accuracy"] < minimum


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", type=Path, help="JSONL file of eval cases")
    ap.add_argument("--history", type=Path, help="append this run's accuracy to a JSONL history")
    ap.add_argument("--min-accuracy", type=float, metavar="FRACTION",
                    help="exit with status 1 when accuracy is below this (0-1), for CI")
    args = ap.parse_args()

    try:
        cases = load_cases(args.cases)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    report = run(cases)
    for r in report["results"]:
        if not r["passed"]:
            print(f"FAIL [{r['college']}] {r['question']}\n"
                  f"  missing: {r['missing']}  should not mention: {r['wrong']}")
    if report["accuracy"] is None:
        print("no cases")
        if args.min_accuracy is not None:
            raise SystemExit(1)
        return
    print(f"{report['passed']}/{report['total']} passed ({report['accuracy']:.1%})")
    for college, accuracy in by_college(report["results"]).items():
        print(f"  {college}: {accuracy:.1%}")
    if args.history:
        record(report, args.history)
    if args.min_accuracy is not None and below(report, args.min_accuracy):
        raise SystemExit(f"accuracy {report['accuracy']:.1%} is below --min-accuracy {args.min_accuracy:.1%}")


if __name__ == "__main__":
    main()
