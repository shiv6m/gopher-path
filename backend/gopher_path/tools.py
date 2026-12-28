"""The tools Gopher Path exposes. The FastAPI app, the MCP server and (later)
the chat agent all call these same functions, so there's one source of truth.

Planning logic here is plain code, never the LLM: prereq checks must be right
every time.
"""

from __future__ import annotations

from typing import Any

from .db import connect

COURSE_COLS = (
    "code, title, credits_min, credits_max, college_code, department, lib_ed, "
    "writing_intensive, typically_offered, prereq_text, catalog_url, description"
)


def _rows(cur) -> list[dict[str, Any]]:
    names = [d.name for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def normalize(code: str) -> str:
    code = " ".join(code.upper().split())
    if " " not in code:  # "CSCI4041" -> "CSCI 4041"
        i = next((k for k, ch in enumerate(code) if ch.isdigit()), len(code))
        code = f"{code[:i]} {code[i:]}"
    return code


def get_course(code: str) -> dict[str, Any] | None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {COURSE_COLS} FROM courses WHERE code = %s", (normalize(code),))
        rows = _rows(cur)
    return rows[0] if rows else None


def search_courses(query: str, subject: str | None = None, lib_ed: str | None = None,
                   limit: int = 10) -> list[dict[str, Any]]:
    """Keyword search (full text). Vector search is added in week 3."""
    sql = (
        f"SELECT {COURSE_COLS}, ts_rank(to_tsvector('english', title || ' ' || coalesce(description,'')), "
        "plainto_tsquery('english', %(q)s)) AS rank FROM courses "
        "WHERE (to_tsvector('english', title || ' ' || coalesce(description,'')) @@ plainto_tsquery('english', %(q)s) "
        "OR code ILIKE %(like)s)"
    )
    params: dict[str, Any] = {"q": query, "like": f"%{query}%", "limit": limit}
    if subject:
        sql += " AND subject = %(subject)s"
        params["subject"] = subject.upper()
    if lib_ed:
        sql += " AND %(lib_ed)s = ANY(lib_ed)"
        params["lib_ed"] = lib_ed
    sql += " ORDER BY rank DESC, code LIMIT %(limit)s"
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return _rows(cur)


def similar_courses(code: str, limit: int = 10) -> list[dict[str, Any]]:
    """Courses whose embeddings are nearest this one's (cosine distance).
    Empty if the course is unknown or hasn't been embedded yet."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT {COURSE_COLS} FROM courses, "
            "(SELECT embedding AS src FROM courses WHERE code = %(code)s AND embedding IS NOT NULL) s "
            "WHERE code <> %(code)s AND embedding IS NOT NULL "
            "ORDER BY embedding <=> src LIMIT %(limit)s",
            {"code": normalize(code), "limit": limit},
        )
        return _rows(cur)


def get_prereqs(code: str) -> dict[str, Any]:
    """Prereqs as AND-of-OR groups, plus the raw text to show users."""
    code = normalize(code)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT group_no, array_agg(requires_code ORDER BY requires_code) "
            "FROM prereqs WHERE course_code = %s GROUP BY group_no ORDER BY group_no",
            (code,),
        )
        groups = [g for _, g in cur.fetchall()]
        cur.execute("SELECT prereq_text FROM courses WHERE code = %s", (code,))
        row = cur.fetchone()
    return {"code": code, "all_of_any": groups, "raw_text": row[0] if row else None}


def unlocks(code: str) -> list[str]:
    """Courses that list this course as a prerequisite."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT course_code FROM prereqs WHERE requires_code = %s ORDER BY 1",
            (normalize(code),),
        )
        return [r[0] for r in cur.fetchall()]


def check_plan(semesters: list[list[str]], completed: list[str] | None = None) -> dict[str, Any]:
    """Validate a plan: is every prereq done in an EARLIER semester?

    semesters: [["CSCI 1133", "MATH 1271"], ["CSCI 1933"], ...]
    completed: courses already taken before semester 1
    """
    done = {normalize(c) for c in (completed or [])}
    problems = []
    for i, term in enumerate(semesters):
        for course in term:
            p = get_prereqs(course)
            for group in p["all_of_any"]:
                if not any(req in done for req in group):
                    problems.append({
                        "semester": i + 1,
                        "course": p["code"],
                        "missing_one_of": group,
                        "catalog_text": p["raw_text"],
                    })
        done |= {normalize(c) for c in term}
    return {"ok": not problems, "problems": problems}
