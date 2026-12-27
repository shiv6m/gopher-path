"""Quality reports over a crawl in data/courses.jsonl.

Usage:
    python -m gopher_path.scraper.report            # prereq parser coverage
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable

# Same path crawl.py writes to; not imported so reports don't need Playwright.
OUT_FILE = Path(__file__).resolve().parents[2] / "data" / "courses.jsonl"


def load_courses(path: Path = OUT_FILE) -> list[dict[str, Any]]:
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def prereq_coverage(courses: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Share of courses with prereq text that parsed into at least one group."""
    with_text = [c for c in courses if c.get("prereq_text")]
    unparsed = [c for c in with_text if not c.get("prereq_groups")]
    parsed = len(with_text) - len(unparsed)
    return {
        "with_prereq_text": len(with_text),
        "parsed": parsed,
        "coverage": parsed / len(with_text) if with_text else None,
        "unparsed": [{"code": c["code"], "prereq_text": c["prereq_text"]} for c in unparsed],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=OUT_FILE, help="courses.jsonl to read")
    ap.add_argument("--show", type=int, default=20, help="how many unparsed examples to print")
    args = ap.parse_args()

    r = prereq_coverage(load_courses(args.file))
    if r["coverage"] is None:
        print("no courses with prereq text")
        return
    print(f"{r['parsed']}/{r['with_prereq_text']} courses with prereq text parsed "
          f"({r['coverage']:.1%})")
    for u in r["unparsed"][: args.show]:
        print(f"  {u['code']}: {u['prereq_text']}")


if __name__ == "__main__":
    main()
