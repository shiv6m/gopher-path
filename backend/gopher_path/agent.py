"""Chat agent: an LLM that answers by calling the functions in tools.py.

The model only decides which tool to call and how to phrase the answer;
every fact comes from a tool result.
"""

from __future__ import annotations

import json
import os
import re
from functools import partial
from typing import Any, Callable

import httpx

from . import tools

LOOKUP_MODEL = "gpt-4o-mini"
PLANNING_MODEL = "gpt-4o"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
MAX_TOOL_ROUNDS = 8

SYSTEM_PROMPT = (
    "You help University of Minnesota Twin Cities students plan courses. "
    "Use the tools for every fact about a course; never guess codes, credits or prereqs. "
    "Cite each course's catalog_url, show raw prereq text, and remind students to "
    "confirm plans with their advisor."
)

Message = dict[str, Any]
Completer = Callable[[list[Message], list[dict[str, Any]]], Message]

_CODE = {"type": "string", "description": 'Course code, e.g. "CSCI 4041"'}
_LIMIT = {"type": "integer", "minimum": 1, "maximum": 25}


def _spec(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required},
    }}


TOOL_SPECS = [
    _spec("search_courses", "Search courses by keyword or topic, optionally by subject "
          '(e.g. "CSCI") or Liberal Education requirement.',
          {"query": {"type": "string"}, "subject": {"type": "string"},
           "lib_ed": {"type": "string"}, "limit": _LIMIT}, ["query"]),
    _spec("get_course", "Full details for one course, including catalog_url.",
          {"code": _CODE}, ["code"]),
    _spec("get_prereqs", "Prereqs as groups; each group needs at least one of its courses.",
          {"code": _CODE}, ["code"]),
    _spec("similar_courses", "Courses with the most similar content to this one.",
          {"code": _CODE, "limit": _LIMIT}, ["code"]),
    _spec("unlocks", "Courses that list this course as a prerequisite.",
          {"code": _CODE}, ["code"]),
    _spec("check_plan", "Check a semester-by-semester plan for prerequisite problems.",
          {"semesters": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
           "completed": {"type": "array", "items": {"type": "string"}}}, ["semesters"]),
]

_PLANNING = re.compile(
    r"\b(plan|planning|schedule|semesters?|graduat\w*|four.year|major|minor|degree|"
    r"double|requirements?|on track)\b", re.I)


def pick_model(history: list[Message]) -> str:
    """Small model for lookups, larger model when the latest question is about
    planning a schedule or a degree."""
    last = next((m.get("content") or "" for m in reversed(history) if m.get("role") == "user"), "")
    return PLANNING_MODEL if _PLANNING.search(last) else LOOKUP_MODEL


TOOLS: dict[str, Callable[..., Any]] = {
    s["function"]["name"]: getattr(tools, s["function"]["name"]) for s in TOOL_SPECS
}


def run_tool(name: str, arguments: str) -> str:
    """Call a tool from a model's tool call and return its result as JSON.
    Errors go back to the model as text so it can retry or explain."""
    if name not in TOOLS:
        return json.dumps({"error": f"unknown tool {name}"})
    try:
        result = TOOLS[name](**json.loads(arguments or "{}"))
    except (TypeError, ValueError) as e:
        return json.dumps({"error": f"bad arguments for {name}: {e}"})
    return json.dumps(result, default=str)


_COURSE_CODE = re.compile(r"\b([A-Z]{2,5}) ?(\d{4}[A-Z]?)\b")


def _collect_urls(value: Any, urls: dict[str, str]) -> None:
    if isinstance(value, dict):
        code = value.get("code") or value.get("course")
        if isinstance(code, str) and value.get("catalog_url"):
            urls.setdefault(code, value["catalog_url"])
        for v in value.values():
            _collect_urls(v, urls)
    elif isinstance(value, list):
        for v in value:
            _collect_urls(v, urls)


def cite_sources(answer: str, messages: list[Message]) -> str:
    """Append a Sources list linking the catalog page of every course the
    answer mentions, using catalog_urls from tool results in the conversation.
    Courses the answer already links are left alone."""
    urls: dict[str, str] = {}
    for m in messages:
        if m.get("role") == "tool":
            try:
                _collect_urls(json.loads(m["content"]), urls)
            except ValueError:
                continue
    mentioned = dict.fromkeys(f"{s} {n}" for s, n in _COURSE_CODE.findall(answer))
    cited = [c for c in mentioned if c in urls and urls[c] not in answer]
    if not cited:
        return answer
    return answer + "\n\nSources:\n" + "\n".join(f"- [{c}]({urls[c]})" for c in cited)


def openai_complete(messages: list[Message], specs: list[dict[str, Any]],
                    model: str = LOOKUP_MODEL, client: httpx.Client | None = None) -> Message:
    client = client or httpx.Client(timeout=120)
    resp = client.post(
        OPENAI_URL,
        headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
        json={"model": model, "messages": messages, "tools": specs},
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]


def chat(history: list[Message], complete: Completer | None = None) -> list[Message]:
    """Run the model on a conversation until it answers without calling tools.
    Returns the new messages (assistant turns and tool results) to append."""
    complete = complete or partial(openai_complete, model=pick_model(history))
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
    new: list[Message] = []
    for _ in range(MAX_TOOL_ROUNDS):
        reply = complete(messages + new, TOOL_SPECS)
        calls = reply.get("tool_calls") or []
        if not calls:
            content = cite_sources(reply.get("content") or "", history + new)
            return [*new, {**reply, "content": content}]
        new.append(reply)
        for call in calls:
            fn = call["function"]
            new.append({"role": "tool", "tool_call_id": call["id"],
                        "content": run_tool(fn["name"], fn["arguments"])})
    raise RuntimeError(f"no answer after {MAX_TOOL_ROUNDS} tool rounds")
