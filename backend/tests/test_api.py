from pathlib import Path

from fastapi.testclient import TestClient

from gopher_path import agent, tools
from gopher_path.api.main import app

from .pdf import make_pdf

client = TestClient(app)


def test_chat_returns_the_new_messages(monkeypatch):
    seen = []

    def fake_chat(history):
        seen.append(history)
        return [{"role": "assistant", "content": "Take CSCI 2011 first."}]

    monkeypatch.setattr(agent, "chat", fake_chat)
    history = [{"role": "user", "content": "prereqs for CSCI 4041?"}]
    resp = client.post("/chat", json={"messages": history})

    assert resp.status_code == 200
    assert resp.json() == {"messages": [{"role": "assistant", "content": "Take CSCI 2011 first."}]}
    assert seen == [history]


def test_chat_needs_a_user_turn_last():
    assert client.post("/chat", json={"messages": []}).status_code == 422
    resp = client.post("/chat", json={"messages": [{"role": "assistant", "content": "hi"}]})
    assert resp.status_code == 422


def test_chat_reports_a_stuck_agent_as_bad_gateway(monkeypatch):
    def stuck(history):
        raise RuntimeError("no answer after 8 tool rounds")

    monkeypatch.setattr(agent, "chat", stuck)
    resp = client.post("/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert resp.status_code == 502


def test_apas_upload_returns_the_parsed_audit():
    text = (Path(__file__).parent / "fixtures" / "apas_sample.txt").read_text()
    pdf = make_pdf(text.splitlines())
    resp = client.post("/apas", files={"file": ("audit.pdf", pdf, "application/pdf")})

    assert resp.status_code == 200
    body = resp.json()
    assert body["in_progress"] == ["CSCI 2041"]
    assert "CSCI 1133" in body["completed"]
    assert body["remaining"][1]["select_from"] == ["CSCI 4041", "CSCI 4061", "CSCI 4511W"]
    assert "saved_id" not in body


def test_apas_upload_saves_only_the_course_list_when_asked(monkeypatch):
    saved = []

    def fake_save(courses):
        saved.append(courses)
        return "tok123"

    monkeypatch.setattr(tools, "save_courses", fake_save)
    text = (Path(__file__).parent / "fixtures" / "apas_sample.txt").read_text()
    pdf = make_pdf(text.splitlines())
    resp = client.post("/apas?save=true", files={"file": ("audit.pdf", pdf, "application/pdf")})

    assert resp.status_code == 200
    body = resp.json()
    assert body["saved_id"] == "tok123"
    assert saved == [body["courses"]]


def test_saved_course_list_lookup(monkeypatch):
    lists = {"tok123": [{"code": "CSCI 2011"}]}
    monkeypatch.setattr(tools, "get_saved_courses", lists.get)
    assert client.get("/saved/tok123").json() == {"courses": [{"code": "CSCI 2011"}]}
    assert client.get("/saved/nope").status_code == 404


def test_apas_upload_rejects_non_pdfs():
    resp = client.post("/apas", files={"file": ("audit.pdf", b"hello", "application/pdf")})
    assert resp.status_code == 422


def test_share_plan_round_trip(monkeypatch):
    plans = {}

    def fake_save(semesters, completed):
        plans["tok456"] = {"semesters": semesters, "completed": completed}
        return "tok456"

    monkeypatch.setattr(tools, "save_plan", fake_save)
    monkeypatch.setattr(tools, "get_plan", plans.get)
    plan = {"semesters": [["CSCI 1133"], ["CSCI 1933"]], "completed": ["MATH 1271"]}

    assert client.post("/plans", json=plan).json() == {"id": "tok456"}
    assert client.get("/plans/tok456").json() == plan
    assert client.get("/plans/nope").status_code == 404
