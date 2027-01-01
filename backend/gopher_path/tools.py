"""The tools Gopher Path exposes. The FastAPI app, the MCP server and (later)
the chat agent all call these same functions, so there's one source of truth.

Planning logic here is plain code, never the LLM: prereq checks must be right
every time.
"""

from __future__ import annotations

import os
import secrets
from typing import Any, Sequence

from psycopg.types.json import Jsonb

from .db import connect
from .db.embed import Embedder, openai_embed, to_vector_literal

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


def rrf_fuse(*rankings: Sequence[str], k: int = 60) -> list[str]:
    """Reciprocal rank fusion: codes ranked high in any list, or present in
    several, come first. k=60 is the usual constant from the RRF paper."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for i, code in enumerate(ranking):
            scores[code] = scores.get(code, 0.0) + 1 / (k + i + 1)
    return sorted(scores, key=lambda c: (-scores[c], c))


def search_courses(query: str, subject: str | None = None, lib_ed: str | None = None,
                   limit: int = 10, embed: Embedder | None = None) -> list[dict[str, Any]]:
    """Hybrid search: full-text plus vector similarity, merged with RRF.
    Without an embedder (no OPENAI_API_KEY) this is keyword search only."""
    if embed is None and os.environ.get("OPENAI_API_KEY"):
        embed = openai_embed
    filters = ""
    params: dict[str, Any] = {"q": query, "like": f"%{query}%", "limit": limit}
    if subject:
        filters += " AND subject = %(subject)s"
        params["subject"] = subject.upper()
    if lib_ed:
        filters += " AND %(lib_ed)s = ANY(lib_ed)"
        params["lib_ed"] = lib_ed
    doc = "to_tsvector('english', title || ' ' || coalesce(description,''))"
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT {COURSE_COLS} FROM courses "
            f"WHERE ({doc} @@ plainto_tsquery('english', %(q)s) OR code ILIKE %(like)s){filters} "
            f"ORDER BY ts_rank({doc}, plainto_tsquery('english', %(q)s)) DESC, code LIMIT %(limit)s",
            params,
        )
        keyword = _rows(cur)
        if embed is None:
            return keyword
        params["vec"] = to_vector_literal(embed([query])[0])
        cur.execute(
            f"SELECT {COURSE_COLS} FROM courses WHERE embedding IS NOT NULL{filters} "
            "ORDER BY embedding <=> %(vec)s::vector LIMIT %(limit)s",
            params,
        )
        semantic = _rows(cur)
    by_code = {r["code"]: r for r in keyword + semantic}
    fused = rrf_fuse([r["code"] for r in keyword], [r["code"] for r in semantic])
    return [by_code[c] for c in fused[:limit]]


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
    """Prereqs as AND-of-OR groups, plus the raw text to show users and the
    catalog page to cite."""
    code = normalize(code)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT group_no, array_agg(requires_code ORDER BY requires_code) "
            "FROM prereqs WHERE course_code = %s GROUP BY group_no ORDER BY group_no",
            (code,),
        )
        groups = [g for _, g in cur.fetchall()]
        cur.execute("SELECT prereq_text, catalog_url FROM courses WHERE code = %s", (code,))
        raw_text, catalog_url = cur.fetchone() or (None, None)
    return {"code": code, "all_of_any": groups, "raw_text": raw_text, "catalog_url": catalog_url}


def unlocks(code: str) -> list[dict[str, Any]]:
    """Courses that list this course as a prerequisite, with their titles and
    catalog pages to cite."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT code, title, catalog_url FROM courses WHERE code IN "
            "(SELECT course_code FROM prereqs WHERE requires_code = %s) ORDER BY code",
            (normalize(code),),
        )
        return _rows(cur)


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
                        "catalog_url": p["catalog_url"],
                    })
        done |= {normalize(c) for c in term}
    return {"ok": not problems, "problems": problems}


def save_courses(courses: list[dict[str, Any]]) -> str:
    """Keep a parsed APAS course list (opt-in only); returns the id to fetch it by."""
    saved_id = secrets.token_urlsafe(16)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO saved_courses (id, courses) VALUES (%s, %s)", (saved_id, Jsonb(courses)))
    return saved_id


def get_saved_courses(saved_id: str) -> list[dict[str, Any]] | None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT courses FROM saved_courses WHERE id = %s", (saved_id,))
        row = cur.fetchone()
    return row[0] if row else None


def save_plan(semesters: list[list[str]], completed: list[str] | None = None) -> str:
    """Store a semester plan for a shareable link; returns the id to fetch it by."""
    plan_id = secrets.token_urlsafe(16)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO saved_plans (id, semesters, completed) VALUES (%s, %s, %s)",
            (plan_id, Jsonb(semesters), Jsonb(completed or [])),
        )
    return plan_id


def get_plan(plan_id: str) -> dict[str, Any] | None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT semesters, completed FROM saved_plans WHERE id = %s", (plan_id,))
        row = cur.fetchone()
    return {"semesters": row[0], "completed": row[1]} if row else None
