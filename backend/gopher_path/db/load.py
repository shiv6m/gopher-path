"""Load data/courses.jsonl into Postgres (idempotent upsert).

    python -m gopher_path.db.load
"""

from __future__ import annotations

import json
from pathlib import Path

from . import connect, init_schema

COURSES = Path(__file__).resolve().parents[2] / "data" / "courses.jsonl"

FIELDS = [
    "code", "subject", "number", "title", "description", "credits_min", "credits_max",
    "college_code", "department", "lib_ed", "writing_intensive", "typically_offered",
    "grading_basis", "repeatable", "exclusions", "prereq_text", "catalog_url", "source_id",
]


def load(path: Path = COURSES) -> int:
    init_schema()
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    cols = ", ".join(FIELDS)
    placeholders = ", ".join(["%s"] * len(FIELDS))
    updates = ", ".join(f"{f} = EXCLUDED.{f}" for f in FIELDS if f != "code")

    with connect() as conn, conn.cursor() as cur:
        for c in rows:
            if c.get("college_code"):
                cur.execute(
                    "INSERT INTO colleges (code, name) VALUES (%s, %s) ON CONFLICT (code) DO NOTHING",
                    (c["college_code"], c.get("college") or c["college_code"]),
                )
        for c in rows:
            cur.execute(
                f"INSERT INTO courses ({cols}) VALUES ({placeholders}) "
                f"ON CONFLICT (code) DO UPDATE SET {updates}, updated_at = now()",
                [c.get(f) for f in FIELDS],
            )
            cur.execute("DELETE FROM prereqs WHERE course_code = %s", (c["code"],))
            for g, group in enumerate(c.get("prereq_groups") or []):
                for req in group:
                    cur.execute(
                        "INSERT INTO prereqs VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                        (c["code"], g, req),
                    )
    return len(rows)


if __name__ == "__main__":
    print(f"loaded {load()} courses")
