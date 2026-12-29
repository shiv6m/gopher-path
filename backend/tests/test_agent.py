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


@pytest.mark.parametrize("question, model", [
    ("what are the prereqs for CSCI 4041?", agent.LOOKUP_MODEL),
    ("is there a course on machine learning?", agent.LOOKUP_MODEL),
    ("plan my next two semesters", agent.PLANNING_MODEL),
    ("can I finish a Psych major and a CS minor by spring 2028?", agent.PLANNING_MODEL),
    ("am I on track to graduate?", agent.PLANNING_MODEL),
])
def test_pick_model_routes_planning_questions_to_the_larger_model(question, model):
    assert agent.pick_model([{"role": "user", "content": question}]) == model


def test_pick_model_reads_the_latest_user_turn():
    history = [{"role": "user", "content": "plan my fall semester"},
               {"role": "assistant", "content": "Here is a plan."},
               {"role": "user", "content": "how many credits is CSCI 2041?"}]
    assert agent.pick_model(history) == agent.LOOKUP_MODEL


def test_chat_calls_openai_with_the_routed_model(monkeypatch):
    used = []

    def fake_complete(messages, specs, model):
        used.append(model)
        return {"role": "assistant", "content": "ok"}

    monkeypatch.setattr(agent, "openai_complete", fake_complete)
    agent.chat([{"role": "user", "content": "plan my next semester"}])
    assert used == [agent.PLANNING_MODEL]


def test_cite_sources_links_mentioned_courses_from_tool_results():
    messages = [
        {"role": "tool", "content": json.dumps([
            {"code": "CSCI 4041", "catalog_url": "https://cat/4041"},
            {"code": "CSCI 5521", "catalog_url": "https://cat/5521"},
        ])},
        {"role": "tool", "content": json.dumps({"code": "AAS 3211W", "catalog_url": "https://cat/3211w"})},
        {"role": "tool", "content": "not json"},
    ]
    answer = "Take CSCI 4041 before CSCI4041-style electives; AAS 3211W is writing intensive. MATH 1271 too."
    cited = agent.cite_sources(answer, messages)
    assert cited.endswith("Sources:\n- [CSCI 4041](https://cat/4041)\n- [AAS 3211W](https://cat/3211w)")


def test_cite_sources_skips_courses_already_linked():
    messages = [{"role": "tool", "content": json.dumps({"code": "CSCI 4041", "catalog_url": "https://cat/4041"})}]
    answer = "See [CSCI 4041](https://cat/4041)."
    assert agent.cite_sources(answer, messages) == answer
    assert agent.cite_sources("No courses here.", messages) == "No courses here."


def test_chat_appends_sources_to_the_final_answer(monkeypatch):
    monkeypatch.setitem(agent.TOOLS, "get_course",
                        lambda code: {"code": "CSCI 4041", "catalog_url": "https://cat/4041"})
    replies = iter([
        {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function", "function": {
            "name": "get_course", "arguments": '{"code": "CSCI 4041"}'}}]},
        {"role": "assistant", "content": "CSCI 4041 is 4 credits."},
    ])
    new = agent.chat([{"role": "user", "content": "credits for 4041?"}], lambda m, s: next(replies))
    assert new[-1]["content"] == "CSCI 4041 is 4 credits.\n\nSources:\n- [CSCI 4041](https://cat/4041)"


def test_cite_sources_uses_catalog_urls_from_plan_problems():
    result = {"ok": False, "problems": [
        {"semester": 2, "course": "CSCI 4041", "missing_one_of": ["CSCI 1933"],
         "catalog_url": "https://cat/4041"}]}
    messages = [{"role": "tool", "content": json.dumps(result)}]
    got = agent.cite_sources("CSCI 4041 needs CSCI 1933 first.", messages)
    assert got.endswith("Sources:\n- [CSCI 4041](https://cat/4041)")
