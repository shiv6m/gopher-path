"""Quality reports over a crawl in data/courses.jsonl.

Usage:
    python -m gopher_path.scraper.report            # prereq parser coverage
    python -m gopher_path.scraper.report --sample 50 > spot_check.md
"""

from __future__ import annotations

import argparse
import json
import random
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


def spot_check(courses: list[dict[str, Any]], n: int, seed: int | None = None) -> str:
    """A markdown checklist of n random courses to compare against the catalog."""
    picked = random.Random(seed).sample(courses, min(n, len(courses)))
    lines = []
    for c in sorted(picked, key=lambda c: c["code"]):
        credits = c.get("credits_min")
        if c.get("credits_max") not in (None, credits):
            credits = f"{credits}-{c['credits_max']}"
        lines += [
            f"- [ ] [{c['code']} - {c.get('title')}]({c.get('catalog_url')})",
            f"  - credits: {credits}; college: {c.get('college_code')}; "
            f"offered: {c.get('typically_offered')}",
            f"  - prereq text: {c.get('prereq_text')}",
            f"  - parsed: {c.get('prereq_groups')}",
        ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=OUT_FILE, help="courses.jsonl to read")
    ap.add_argument("--show", type=int, default=20, help="how many unparsed examples to print")
    ap.add_argument("--sample", type=int, help="print a spot-check list of N random courses instead")
    ap.add_argument("--seed", type=int, help="random seed for --sample")
    args = ap.parse_args()

    courses = load_courses(args.file)
    if args.sample:
        print(spot_check(courses, args.sample, args.seed))
        return
    r = prereq_coverage(courses)
    if r["coverage"] is None:
        print("no courses with prereq text")
        return
    print(f"{r['parsed']}/{r['with_prereq_text']} courses with prereq text parsed "
          f"({r['coverage']:.1%})")
    for u in r["unparsed"][: args.show]:
        print(f"  {u['code']}: {u['prereq_text']}")


if __name__ == "__main__":
    main()
