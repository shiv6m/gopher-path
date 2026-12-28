"""HTTP API for the web app.   uvicorn gopher_path.api.main:app --reload"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .. import tools

app = FastAPI(title="Gopher Path API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/courses/search")
def search(q: str, subject: str | None = None, lib_ed: str | None = None, limit: int = 10):
    return tools.search_courses(q, subject=subject, lib_ed=lib_ed, limit=min(limit, 50))


@app.get("/courses/{code}")
def course(code: str):
    c = tools.get_course(code)
    if not c:
        raise HTTPException(404, f"{code} not found")
    return c


@app.get("/courses/{code}/prereqs")
def prereqs(code: str):
    return tools.get_prereqs(code)


@app.get("/courses/{code}/similar")
def similar(code: str, limit: int = 10):
    return tools.similar_courses(code, limit=min(limit, 50))


@app.get("/courses/{code}/unlocks")
def unlocks(code: str):
    return tools.unlocks(code)


class Plan(BaseModel):
    semesters: list[list[str]]
    completed: list[str] = []


@app.post("/plans/check")
def check(plan: Plan):
    return tools.check_plan(plan.semesters, plan.completed)
