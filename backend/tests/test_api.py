from fastapi.testclient import TestClient

from gopher_path import agent
from gopher_path.api.main import app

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
