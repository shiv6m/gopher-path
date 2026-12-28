"""Fill courses.embedding for rows that don't have one yet (resumable).

    OPENAI_API_KEY=... python -m gopher_path.db.embed
"""

from __future__ import annotations

import os
from typing import Any, Callable, Sequence

import httpx

from . import connect

MODEL = "text-embedding-3-small"  # 1536 dims, matches courses.embedding
OPENAI_URL = "https://api.openai.com/v1/embeddings"

Embedder = Callable[[Sequence[str]], list[list[float]]]


def embedding_text(course: dict[str, Any]) -> str:
    """What gets embedded: code and title first, then the catalog description."""
    head = f"{course['code']}: {course['title']}"
    desc = (course.get("description") or "").strip()
    return f"{head}\n{desc}" if desc else head


def to_vector_literal(vec: Sequence[float]) -> str:
    """pgvector's text input format, so no adapter package is needed."""
    return "[" + ",".join(repr(float(x)) for x in vec) + "]"


def openai_embed(texts: Sequence[str], client: httpx.Client | None = None) -> list[list[float]]:
    client = client or httpx.Client(timeout=60)
    resp = client.post(
        OPENAI_URL,
        headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
        json={"model": MODEL, "input": list(texts)},
    )
    resp.raise_for_status()
    data = sorted(resp.json()["data"], key=lambda d: d["index"])
    return [d["embedding"] for d in data]


def embed_missing(embed: Embedder = openai_embed, batch_size: int = 100) -> int:
    """Embed courses with a NULL embedding, one committed batch at a time."""
    done = 0
    with connect() as conn:
        while True:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT code, title, description FROM courses WHERE embedding IS NULL "
                    "ORDER BY code LIMIT %s",
                    (batch_size,),
                )
                rows = [dict(zip(("code", "title", "description"), r)) for r in cur.fetchall()]
                if not rows:
                    return done
                vectors = embed([embedding_text(r) for r in rows])
                cur.executemany(
                    "UPDATE courses SET embedding = %s::vector WHERE code = %s",
                    [(to_vector_literal(v), r["code"]) for v, r in zip(vectors, rows)],
                )
            conn.commit()
            done += len(rows)


if __name__ == "__main__":
    print(f"embedded {embed_missing()} courses")
