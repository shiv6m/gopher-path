"""Run advising questions with known answers through the agent and score them.

Each line of the cases file is a JSON object:
    {"question": "...", "college": "CSE", "expect": ["CSCI 2011"], "reject": ["CSCI 1933"]}
A case passes when the answer names every course in `expect` and none in `reject`.

Usage:
    OPENAI_API_KEY=... python -m gopher_path.evals evals/cases.jsonl
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable

from . import agent

Ask = Callable[[str], str]


def load_cases(path: Path) -> list[dict[str, Any]]:
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", type=Path, help="JSONL file of eval cases")
    args = ap.parse_args()

    report = run(load_cases(args.cases))
    for r in report["results"]:
        if not r["passed"]:
            print(f"FAIL [{r['college']}] {r['question']}\n"
                  f"  missing: {r['missing']}  should not mention: {r['wrong']}")
    if report["accuracy"] is None:
        print("no cases")
        return
    print(f"{report['passed']}/{report['total']} passed ({report['accuracy']:.1%})")


if __name__ == "__main__":
    main()
