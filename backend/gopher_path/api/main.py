"""HTTP API for the web app.   uvicorn gopher_path.api.main:app --reload"""

from typing import Any

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .. import agent, apas, tools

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


@app.post("/plans")
def share_plan(plan: Plan):
    return {"id": tools.save_plan(plan.semesters, plan.completed)}


@app.get("/plans/{plan_id}")
def shared_plan(plan_id: str):
    plan = tools.get_plan(plan_id)
    if plan is None:
        raise HTTPException(404, "no shared plan with that id")
    return plan


@app.post("/apas")
async def apas_audit(file: UploadFile, save: bool = False):
    """Upload an APAS PDF; get back courses taken and requirements left.
    The PDF is parsed in memory and never stored. With save=true the parsed
    course list (and nothing else) is kept, and its id comes back as saved_id."""
    try:
        audit = apas.parse_audit(await file.read())
    except ValueError as e:
        raise HTTPException(422, str(e))
    if save:
        audit["saved_id"] = tools.save_courses(audit["courses"])
    return audit


@app.get("/saved/{saved_id}")
def saved_courses(saved_id: str):
    courses = tools.get_saved_courses(saved_id)
    if courses is None:
        raise HTTPException(404, "no saved course list with that id")
    return {"courses": courses}


class Chat(BaseModel):
    messages: list[dict[str, Any]]


@app.post("/chat")
def chat(body: Chat):
    """Send the conversation so far; get back the new assistant and tool messages
    to append before the next turn."""
    if not body.messages or body.messages[-1].get("role") != "user":
        raise HTTPException(422, "the last message must be from the user")
    try:
        return {"messages": agent.chat(body.messages)}
    except RuntimeError as e:
        raise HTTPException(502, str(e))
