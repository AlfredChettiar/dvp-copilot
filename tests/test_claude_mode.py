"""Claude mode: a stand-in for the claude CLI calls the real MCP tools and streams the same events, so no LLM runs."""

import json
import sys

import pytest
from starlette.testclient import TestClient

from dvp_copilot import web
from dvp_copilot.backends import claude

FAKE = """
import json, os, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["mcpServers"]["dvp"]
os.environ.update(cfg["env"])
from dvp_copilot import mcp_server
say = lambda **e: print(json.dumps(e), flush=True)
request = sys.stdin.read()
say(type="system", subtype="init", session_id="s1", model="claude-test", mcp_servers=[{"name": "dvp", "status": "connected"}])
for name, args in json.loads(sys.argv[2]):
    getattr(mcp_server, name)(**args)
    say(type="user", message={})
say(type="result", **json.loads(sys.argv[3]))
"""


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Script the next run: cli(calls, result text). Returns the list of commands the app built."""
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE, encoding="utf-8")
    script, commands = {}, []

    def command(mcp_config, *args):
        commands.append(args)
        return [
            sys.executable,
            str(fake),
            str(mcp_config),
            json.dumps(script["calls"]),
            json.dumps(script["reply"]),
        ]

    monkeypatch.setattr(claude, "claude_command", command)

    def plan(calls, text="", **reply):
        script.update(calls=calls, reply={"subtype": "success", "is_error": False, "result": text, **reply})
        return commands

    return plan


def run(app, text):
    events = []
    app.send(text, events.append)
    return events


def test_claude_run_streams_steps_and_ends_in_the_solver_verdict(ccx, cli, tmp_path):
    app = web.App(tmp_path / "out")
    app.reset("claude")
    cli([("get_clause", {"clause_id": "DVP-FR-03"}), ("apply_load_case", {"clause_id": "DVP-FR-03"}), ("solve", {})],
        "**PASS** ≤ yield/1.5")  # fmt: skip
    events = run(app, "Will the frame survive hard cornering?")
    assert [e["tool"] for e in events if e["type"] == "tool"] == ["get_clause", "apply_load_case", "solve"]
    done = events[-1]
    assert done["summary"]["clause"]["id"] == "DVP-FR-03" and done["summary"]["results"]["overall"] == "PASS"
    assert done["field"] and done["model"] == "claude-test" and "≤" in done["reply"]


def test_claude_question_is_answered_in_a_resumed_session(ccx, cli, tmp_path):
    app = web.App(tmp_path / "out")
    app.reset("claude")
    ask = [("get_clause", {"clause_id": "DVP-FR-04"}), ("ask_engineer", {"question": "Rated luggage mass?"})]
    commands = cli(ask)
    done = run(app, "Check the pillion and luggage overload case")[-1]
    assert done["question"] == "Rated luggage mass?" and "between 0.5 and 50 kg" in done["reply"]
    assert "--resume" not in commands[0]

    assert (
        run(app, "900 kg")[-1]["summary"]["stop_reason"] == "input_rejected"
    )  # checked in code: Claude not called
    assert len(commands) == 1

    cli(
        [("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 5}}), ("solve", {})],
        "PASS",
    )
    done = run(app, "5 kg")[-1]
    assert done["summary"]["results"]["overall"] == "PASS"
    assert commands[1][commands[1].index("--resume") + 1] == "s1"


def test_guardrails_still_block_a_value_the_engineer_did_not_give(cli, tmp_path):
    app = web.App(tmp_path / "out")
    app.reset("claude")
    cli(
        [("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 15}})],
        "I assumed 15 kg.",
    )
    events = run(app, "Check the pillion and luggage overload case")
    step = next(e for e in events if e["type"] == "tool")
    assert not step["ok"] and "not a mass the engineer gave" in step["detail"]
    assert events[-1]["field"] is None


def test_a_verdict_without_a_solve_is_marked(cli, tmp_path):
    app = web.App(tmp_path / "out")
    app.reset("claude")
    cli([], "DVP-FR-01 will PASS.")
    done = run(app, "Will it survive a bump?")[-1]
    assert done["reply"].startswith("No verdict") and done["field"] is None


def test_out_of_scope_is_refused_without_calling_claude(cli, tmp_path):
    app = web.App(tmp_path / "out")
    app.reset("claude")
    commands = cli([])
    assert run(app, "What is the fatigue life?")[-1]["summary"]["stop_reason"] == "out_of_scope"
    assert not commands


def test_login_and_limit_errors_say_what_to_do(cli, tmp_path):
    app = web.App(tmp_path / "out")
    app.reset("claude")
    cli([], "Not logged in", is_error=True)
    with pytest.raises(claude.ClaudeNotReady, match="/login"):
        run(app, "Will it survive a bump?")
    cli([], "You've hit your session limit", is_error=True)
    with pytest.raises(claude.ClaudeNotReady, match="after the reset"):
        run(app, "Will it survive a bump?")


def test_request_goes_to_stdin_and_only_the_dvp_tools_are_allowed(tmp_path):
    cmd = claude.claude_command(tmp_path / "mcp.json", "sonnet", "rules")
    assert cmd[cmd.index("--tools") + 1] == "" and cmd[cmd.index("--allowedTools") + 1] == "mcp__dvp"
    assert cmd[cmd.index("-p") + 1].startswith("--")  # no prompt argument


def test_the_page_says_when_claude_code_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(claude.shutil, "which", lambda name: None)
    info = TestClient(web.create_app(tmp_path)).get("/api/info?check=claude").json()
    assert info["claude_model"] == web.CLAUDE_MODEL and "not installed" in info["problem"]
