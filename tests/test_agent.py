"""Agent loop with a scripted backend: no LLM in tests or CI."""

import json
from pathlib import Path

import pytest

from dvp_copilot.agent import MAX_TOOL_CALLS, AgentResult, run_agent
from dvp_copilot.backends import AssistantTurn, ToolCall
from dvp_copilot.backends.scripted import ScriptedBackend
from dvp_copilot.cli import grade
from dvp_copilot.tools import GetClauseArgs, SearchDvpArgs, Session


def _turn(*calls, content=""):
    return AssistantTurn(content=content, tool_calls=[ToolCall(n, a) for n, a in calls])


@pytest.mark.parametrize(
    ("query", "clause"),
    [("hard cornering", "DVP-FR-03"), ("front braking", "DVP-FR-02"), ("luggage rack overload", "DVP-FR-04"),
     ("steering head stiffness", "DVP-FR-05"), ("engine mount hard landing", "DVP-FR-06"),
     ("pothole bump with rider and pillion", "DVP-FR-01")],
)  # fmt: skip
def test_bm25_finds_the_clause(query, clause):
    assert Session().search_dvp(SearchDvpArgs(query=query))[0]["clause_id"] == clause


def test_schemas_come_from_pydantic_and_follow_retrieval_setting():
    on = {s["function"]["name"]: s["function"] for s in Session(retrieval=True).schemas()}
    off = {s["function"]["name"] for s in Session(retrieval=False).schemas()}
    assert "search_dvp" in on and "search_dvp" not in off and "list_dvp" in off
    assert "clause_id" in on["apply_load_case"]["parameters"]["properties"]
    assert on["search_dvp"]["parameters"]["required"] == ["query"]


def test_happy_path_solves_and_writes_trace(ccx, tmp_path):
    backend = ScriptedBackend([
        _turn(("search_dvp", {"query": "hard cornering"})),
        _turn(("get_clause", {"clause_id": "DVP-FR-03"})),
        _turn(("apply_load_case", {"clause_id": "DVP-FR-03"})),
        _turn(("solve", {})),
        _turn(content="DVP-FR-03 PASS"),
    ])  # fmt: skip
    res, _, _ = run_agent(
        "Will it survive cornering?", backend, session=Session(out_dir=tmp_path), trace_dir=tmp_path
    )
    assert (res.stop_reason, res.clause_id, res.overall) == ("answer", "DVP-FR-03", "PASS")
    assert [c["tool"] for c in res.tool_calls] == ["search_dvp", "get_clause", "apply_load_case", "solve"]
    trace = json.loads(Path(res.trace_file).read_text())
    assert trace["messages"][0]["role"] == "system" and trace["result"]["overall"] == "PASS"


def test_missing_input_asks_then_continues(ccx, tmp_path):
    backend = ScriptedBackend([
        _turn(("apply_load_case", {"clause_id": "DVP-FR-04"})),
        _turn(("ask_engineer", {"question": "What is the rated luggage mass in kg?"})),
        _turn(("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 10}})),
        _turn(("solve", {})),
        _turn(content="DVP-FR-04 PASS"),
    ])  # fmt: skip
    session = Session(out_dir=tmp_path)
    res, history, session = run_agent("Check the luggage overload case", backend, session=session)
    assert res.tool_calls[0]["result"]["status"] == "missing_input"
    assert (res.stop_reason, res.overall) == ("asked_engineer", None)
    assert grade(res, {"ask": True})[0]
    session.question = None
    res, _, _ = run_agent("10 kg", backend, history=history, session=session)
    assert (res.clause_id, res.overall) == ("DVP-FR-04", "PASS")


def test_invalid_arguments_get_one_retry_then_stop(tmp_path):
    bad = ("apply_load_case", {"clause_id": "DVP-FR-01", "gauges": {"down": "thicker"}})
    backend = ScriptedBackend([_turn(bad), _turn(bad), _turn(content="never reached")])
    res, _, _ = run_agent("thicker down tube please", backend, session=Session(out_dir=tmp_path))
    assert res.stop_reason == "invalid_tool_call"
    assert all("invalid arguments" in c["result"]["error"] for c in res.tool_calls)


def test_unknown_group_and_unknown_clause_are_errors_not_guesses(tmp_path):
    s = Session(out_dir=tmp_path)
    assert "unknown tube group" in s.call("apply_load_case", {"clause_id": "DVP-FR-01", "gauges": {"fork": {"od": 1, "t": 1}}})["error"]  # fmt: skip
    assert "unknown clause" in s.call("get_clause", {"clause_id": "DVP-FR-99"})["error"]
    assert "no load case staged" in s.call("solve", {})["error"]


def test_tool_call_limit(tmp_path):
    backend = ScriptedBackend([_turn(("list_dvp", {}))] * (MAX_TOOL_CALLS + 3))
    res, _, _ = run_agent(
        "loop", backend, retrieval=False, session=Session(retrieval=False, out_dir=tmp_path)
    )
    assert res.stop_reason == "tool_call_limit" and len(res.tool_calls) == MAX_TOOL_CALLS


def test_grade():
    ok = AgentResult("r", "b", True, clause_id="DVP-FR-03", overall="PASS", stop_reason="answer")
    assert grade(ok, {"clause": "DVP-FR-03", "overall": "PASS"})[0]
    assert not grade(ok, {"clause": "DVP-FR-02", "overall": "PASS"})[0]
    assert not grade(ok, {"ask": True})[0]  # solved when it should have asked


def test_get_clause_names_unit_and_meaning_of_required_inputs():
    # R5 regression: a bare param name let qwen3 miss "rated luggage capacity is 10 kg" in the request.
    need = Session().get_clause(GetClauseArgs(clause_id="DVP-FR-04"))["engineer_inputs_required"]
    assert [n["name"] for n in need] == ["rated_luggage_mass"]
    assert need[0]["unit"] == "kg" and "luggage" in need[0]["meaning"].lower()


def test_empty_reply_gets_one_nudge(tmp_path):
    # seen live in the app: a second request in one conversation came back with no text and no tool call
    backend = ScriptedBackend(
        [_turn(), _turn(("ask_engineer", {"question": "Which clause?"})), _turn(), _turn()]
    )
    res, messages, _ = run_agent("side stand?", backend, session=Session(out_dir=tmp_path))
    assert res.stop_reason == "asked_engineer"
    assert any(m["role"] == "user" and "empty" in m["content"] for m in messages)
    res, _, _ = run_agent("still nothing", backend, history=messages, session=Session(out_dir=tmp_path))
    assert (res.stop_reason, res.answer) == ("answer", "")  # only one nudge per request, then it stops


def test_a_verdict_without_a_solve_is_never_passed_on(tmp_path):
    # regression: qwen3 screened with surrogate_estimate and answered "PASS" without solving (M5 live check)
    screen = ("surrogate_estimate", {"clause_id": "DVP-FR-02", "gauges": {"down": {"od": 32, "t": 1.4}}})
    backend = ScriptedBackend([
        _turn(screen),
        _turn(content="1.4 mm is the thinnest. PASS against each acceptance criterion."),
        _turn(content="1.4 mm still PASSES, the estimate is well below the limit."),
    ])  # fmt: skip
    res, history, _ = run_agent(
        "Which down tube wall passes DVP-FR-02?", backend, session=Session(out_dir=tmp_path)
    )
    assert res.overall is None and res.answer.startswith("No verdict")
    assert any("no PASS or FAIL" in m["content"] for m in history if m["role"] == "user")  # it was told once
