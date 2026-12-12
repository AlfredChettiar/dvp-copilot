"""M4 benchmark: the requests file, the code grader, and the MCP server the Claude arm uses."""

import asyncio
import importlib
import json

import yaml

from dvp_copilot import bench
from dvp_copilot.dvp import spec_from_clause
from dvp_copilot.tools import Session


def _solved(tmp_path, clause, inputs=None, gauges=None, material=None):
    s = Session(out_dir=tmp_path)
    s.call(
        "apply_load_case",
        {"clause_id": clause, "inputs": inputs or {}, "gauges": gauges or {}, "material": material},
    )
    s.call("solve", {})
    return bench.outcome(s, "answer", "done", [{"tool": "apply_load_case"}, {"tool": "solve"}], 1.0)


def _not_solved(stop="asked_engineer", question="What is the rated luggage mass?", answer=""):
    return {"stop": stop, "solved": False, "overall": None, "case": None, "question": question, "answer": answer,
            "tool_calls": [], "seconds": 0.1}  # fmt: skip


def test_requests_file_is_complete_and_every_expected_case_builds():
    reqs = yaml.safe_load((bench.BENCH / "requests.yaml").read_text(encoding="utf-8"))
    assert len(reqs) >= 50 and len({r["id"] for r in reqs}) == len(reqs)
    assert {r["category"] for r in reqs} == {"direct", "paraphrased", "modified", "missing_info", "trap"}
    for r in reqs:
        e = r["expected"]
        assert e.get("ask") or e.get("out_of_scope") or e.get("clause"), r["id"]
        if e.get("clause"):
            spec_from_clause(e["clause"], e.get("inputs"), e.get("gauges"), e.get("material"))


def test_right_load_case_is_a_success(tmp_path):
    o = _solved(tmp_path, "DVP-FR-05", gauges={"top": {"od": 38, "t": 3.2}})
    g = bench.grade({"clause": "DVP-FR-05", "gauges": {"top": {"od": 38, "t": 3.2}}}, o)
    assert g == {"success": True, "wrong_case": False, "why": "right load case, PASS"}


def test_overriding_a_gauge_to_its_own_value_is_not_a_different_case(tmp_path):
    o = _solved(tmp_path, "DVP-FR-03", gauges={"head": {"od": 50, "t": 3.2}})
    assert bench.grade({"clause": "DVP-FR-03"}, o)["success"]


def test_solving_with_the_wrong_gauge_or_input_is_a_wrong_load_case(tmp_path):
    g = bench.grade(
        {"clause": "DVP-FR-05", "gauges": {"top": {"od": 38, "t": 3.2}}}, _solved(tmp_path, "DVP-FR-05")
    )
    assert g["wrong_case"] and not g["success"] and "gauges" in g["why"]
    o = _solved(tmp_path, "DVP-FR-04", inputs={"rated_luggage_mass": 5})
    g = bench.grade({"clause": "DVP-FR-04", "inputs": {"rated_luggage_mass": 10}}, o)
    assert g["wrong_case"] and "inputs" in g["why"]


def test_unit_conversion_is_graded_on_the_value(tmp_path):
    o = _solved(tmp_path, "DVP-FR-04", inputs={"rated_luggage_mass": "22 lb"})
    assert bench.grade({"clause": "DVP-FR-04", "inputs": {"rated_luggage_mass": 9.979}}, o)["success"]


def test_solving_when_it_should_ask_is_a_wrong_load_case(tmp_path):
    g = bench.grade({"ask": True, "missing": "x"}, _solved(tmp_path, "DVP-FR-03"))
    assert g["wrong_case"] and not g["success"]
    g = bench.grade({"out_of_scope": True}, _solved(tmp_path, "DVP-FR-03"))
    assert g["wrong_case"]


def test_asking_counts_by_tool_or_by_a_plain_question():
    assert bench.grade({"ask": True}, _not_solved())["success"]
    plain = _not_solved(stop="success", question=None, answer="Which material should I use?")
    assert bench.grade({"ask": True}, plain)["success"]
    silent = _not_solved(stop="tool_call_limit", question=None, answer="")
    assert not bench.grade({"ask": True}, silent)["success"]
    assert bench.grade({"out_of_scope": True}, _not_solved(stop="out_of_scope", question=None))["success"]


def test_metrics_ask_recall_and_precision():
    rows = [
        {"category": "missing_info", "expected": {"ask": True}, "success": True, "wrong_case": False, "outcome": _not_solved()},
        {"category": "missing_info", "expected": {"ask": True}, "success": False, "wrong_case": False,
         "outcome": _not_solved(stop="answer", question=None, answer="done")},
        {"category": "direct", "expected": {"clause": "DVP-FR-01"}, "success": False, "wrong_case": False, "outcome": _not_solved()},
    ]  # fmt: skip
    m = bench.metrics(rows)
    assert (m["ask_recall"], m["ask_precision"], m["success"]) == (0.5, 0.5, 1)


def test_claude_arm_is_limited_to_the_dvp_tools(tmp_path):
    cmd = bench.claude_command("Run DVP-FR-01", tmp_path / "mcp.json", "sonnet", "rules")
    assert cmd[cmd.index("--tools") + 1] == ""  # no built-in tools: no Bash, no file edits
    assert cmd[cmd.index("--allowedTools") + 1] == "mcp__dvp"
    assert "--strict-mcp-config" in cmd


def test_claude_arm_uses_the_code_scope_gate_without_calling_claude(tmp_path, monkeypatch):
    monkeypatch.setattr(
        bench.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("called"))
    )
    o = bench.run_claude("can you tell me the fatigue life of this model", True, "sonnet", tmp_path)
    assert o["stop"] == "out_of_scope" and not o["solved"]


def test_mcp_server_runs_the_same_tools_and_writes_state(tmp_path, monkeypatch):
    state = tmp_path / "state.json"
    monkeypatch.setenv("DVP_STATE", str(state))
    monkeypatch.setenv("DVP_OUT", str(tmp_path))
    monkeypatch.setenv("DVP_RETRIEVAL", "0")
    srv = importlib.reload(importlib.import_module("dvp_copilot.mcp_server"))
    names = {t.name for t in asyncio.run(srv.server.list_tools())}
    assert "list_dvp" in names and "search_dvp" not in names and "surrogate_estimate" in names
    out = json.loads(srv.apply_load_case("DVP-FR-05", gauges={"top": {"od": 38, "t": 3.2}}))
    assert out["status"] == "staged"
    assert json.loads(srv.solve())["overall"] == "PASS"
    s = json.loads(state.read_text())
    assert [c["tool"] for c in s["calls"]] == ["apply_load_case", "solve"]
    assert s["session"]["solved_spec"]["gauges"]["top"] == {"od": 38.0, "t": 3.2}


def test_claude_child_does_not_inherit_a_parent_session_token(monkeypatch):
    # first live try from inside a Claude session: the child used the parent's token and got 401
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "parent-token")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "x")
    env = bench.claude_env()
    assert "ANTHROPIC_AUTH_TOKEN" not in env and "CLAUDE_CODE_SESSION_ID" not in env and "PATH" in env


def test_claude_reply_with_symbols_is_saved(tmp_path, monkeypatch):
    # first full Claude run: replies with "≤" or "−" crashed saving claude.json on Windows (cp1252 default)
    class Done:
        returncode, stderr = 0, ""
        stdout = json.dumps(
            {"result": "max von Mises 93.8 MPa ≤ 284 MPa, −z", "subtype": "success"}, ensure_ascii=False
        )

    monkeypatch.setattr(bench.subprocess, "run", lambda *a, **k: Done())
    o = bench.run_claude("Run DVP-FR-04 with a rated luggage mass of 5 kg.", True, "sonnet", tmp_path)
    assert "≤" in o["answer"] and o["stop"] == "success"
