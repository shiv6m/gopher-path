import inspect
import json

import pytest

from gopher_path import agent


def test_tool_specs_match_tool_signatures():
    for spec in agent.TOOL_SPECS:
        fn = spec["function"]
        params = inspect.signature(agent.TOOLS[fn["name"]]).parameters
        assert set(fn["parameters"]["properties"]) <= set(params)
        required = {n for n, p in params.items() if p.default is inspect.Parameter.empty}
        assert set(fn["parameters"]["required"]) == required


def test_run_tool_reports_errors_to_the_model(monkeypatch):
    monkeypatch.setitem(agent.TOOLS, "get_course", lambda code: {"code": code})
    assert json.loads(agent.run_tool("get_course", '{"code": "CSCI 4041"}')) == {"code": "CSCI 4041"}
    assert "unknown tool" in json.loads(agent.run_tool("drop_course", "{}"))["error"]
    assert "bad arguments" in json.loads(agent.run_tool("get_course", '{"course": "x"}'))["error"]
    assert "bad arguments" in json.loads(agent.run_tool("get_course", "{not json"))["error"]


def test_chat_runs_tool_calls_until_the_model_answers(monkeypatch):
    monkeypatch.setitem(agent.TOOLS, "get_prereqs", lambda code: {"code": code, "all_of_any": [["CSCI 2011"]]})
    seen = []

    def complete(messages, specs):
        seen.append(messages)
        if len(seen) == 1:
            return {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function", "function": {
                "name": "get_prereqs", "arguments": '{"code": "CSCI 4041"}'}}]}
        return {"role": "assistant", "content": "You need CSCI 2011 first."}

    new = agent.chat([{"role": "user", "content": "prereqs for 4041?"}], complete)

    assert [m["role"] for m in new] == ["assistant", "tool", "assistant"]
    assert json.loads(new[1]["content"])["all_of_any"] == [["CSCI 2011"]]
    assert new[-1]["content"] == "You need CSCI 2011 first."
    assert seen[0][0]["role"] == "system"
    assert seen[1][-1]["tool_call_id"] == "c1"


def test_chat_gives_up_after_too_many_tool_rounds(monkeypatch):
    monkeypatch.setitem(agent.TOOLS, "unlocks", lambda code: [])
    loop = {"role": "assistant", "tool_calls": [{"id": "c", "type": "function", "function": {
        "name": "unlocks", "arguments": '{"code": "CSCI 1133"}'}}]}
    with pytest.raises(RuntimeError):
        agent.chat([{"role": "user", "content": "hi"}], lambda m, s: loop)
