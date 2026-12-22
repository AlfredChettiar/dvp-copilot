"""Claude Code as the planner: ``claude -p`` headless with only the DVP tools, on the logged-in Claude plan (no API key).

Claude Code runs its own agent loop, so this backend replaces ``run_agent`` instead of feeding it turns. The tools run
in ``mcp_server.py`` with the same ``Session`` checks as the local model; that server writes its calls and session
state to a file, and this module reads them back while Claude works. Used by the web app and the benchmark."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ..agent import NO_VERDICT, SYSTEM_PROMPT, AgentResult
from ..inputs import RequiredInput
from ..schemas import LoadCaseSpec
from ..scope import refusal, unsupported
from ..tools import Session

DEFAULT_MODEL = "sonnet"  # the model line the benchmark ran
TIMEOUT = 900  # seconds per request
RULES = """
After ask_engineer, stop and end your reply: the engineer answers in the next message.
Use only the dvp tools. The app shows the load case, checks and results in a summary card, so end with at most 100 words:
the clause, the verdict, what governs it and any assumption. Plain sentences or short bullets, no tables or headings."""
LOGIN = "Run `claude` in a terminal, use /login once, then try again."


class ClaudeNotReady(RuntimeError):
    """The claude CLI cannot run: not installed, not logged in, or at its usage limit."""


def claude_env() -> dict[str, str]:
    """The environment for ``claude -p`` without a parent Claude session's variables: launched from inside another
    Claude session, they point the child at that session's short-lived token. The CLI must use its own login."""
    host = ("ANTHROPIC_", "CLAUDE", "USE_LOCAL_OAUTH", "USE_STAGING_OAUTH")
    return {k: v for k, v in os.environ.items() if not k.startswith(host)}


def claude_command(mcp_config: Path, model: str, system_prompt: str, *extra: str) -> list[str]:
    """The request goes in on stdin, so text typed by the engineer is never read as a CLI option."""
    return ["claude", "-p", "--model", model,
            "--mcp-config", str(mcp_config), "--strict-mcp-config", "--tools", "",
            "--allowedTools", "mcp__dvp", "--system-prompt", system_prompt,
            "--setting-sources", "project", "--max-turns", "30", *extra]  # fmt: skip


def write_mcp_config(work: Path, retrieval: bool, user_text: str | None) -> Path:
    """The dvp server for one run; its state goes to ``work/state.json``."""
    env = {"DVP_RETRIEVAL": "1" if retrieval else "0", "DVP_STATE": str(work / "state.json"), "DVP_OUT": str(work),
           "DVP_USER_TEXT": user_text or "",
           **{k: os.environ[k] for k in ("CCX_PATH", "DVP_GUARDRAILS") if k in os.environ}}  # fmt: skip
    server = {"command": sys.executable, "args": ["-m", "dvp_copilot.mcp_server"], "env": env}
    path = work / "mcp.json"
    path.write_text(json.dumps({"mcpServers": {"dvp": server}}, indent=2), encoding="utf-8")
    return path


def read_state(work: Path, session: Session) -> list[dict]:
    """Load the server's session state into ``session`` and return its tool calls so far."""
    path = work / "state.json"
    if not path.exists():
        return []
    st = json.loads(path.read_text(encoding="utf-8"))
    s = st["session"]
    session.result, session.question = s["result"], s["question"]
    session.pending = [RequiredInput(**n) for n in s["pending"]]
    if s["solved_spec"]:
        session.spec = session.solved_spec = LoadCaseSpec.model_validate(s["solved_spec"])
    return st["calls"]


def raise_if_not_ready(reply: dict) -> None:
    text = reply.get("result") or ""
    if "hit your" in text and "limit" in text:
        raise ClaudeNotReady(f"Claude Code: {text}. Try again after the reset.")
    if reply.get("is_error") and ("authenticat" in str(reply) or "Not logged in" in text):
        raise ClaudeNotReady(f"Claude Code: {text}. {LOGIN}")


def problem() -> str | None:
    """Why Claude mode cannot run right now, in words an engineer can act on, or None when it is ready."""
    if not shutil.which("claude"):
        return ("Claude Code is not installed, or `claude` is not on PATH. Install it from https://claude.com/claude-code, "
                "log in once, then restart this app.")  # fmt: skip
    r = subprocess.run(["claude", "auth", "status"], check=False, env=claude_env(), capture_output=True, text=True,
                       encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60)  # fmt: skip
    try:
        logged_in = json.loads(r.stdout)["loggedIn"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return None  # another CLI version: let the first request report what is wrong
    return None if logged_in else f"Claude Code is installed but not logged in. {LOGIN}"


class ClaudeBackend:
    """One conversation with Claude Code. Follow-up messages resume the same Claude session."""

    def __init__(self, model: str = DEFAULT_MODEL, on_think: Callable[[], None] = lambda: None):
        self.model, self.on_think = model, on_think
        self.name = f"claude:{model}"
        self.work: Path | None = None
        self.claude_session: str | None = None
        self.served_model: str | None = None

    def run(
        self, request: str, session: Session, out_dir: Path, on_tool: Callable[[dict], None] | None = None
    ) -> AgentResult:
        """What ``run_agent`` does for the other backends: one request to an answer or a question."""
        t0 = time.perf_counter()
        session.user_text = f"{session.user_text or ''}\n{request}".strip()  # plans are checked against this
        res = AgentResult(request=request, backend=self.name, retrieval=session.retrieval)
        if kind := unsupported(request):  # the same code gate as run_agent
            res.answer, res.stop_reason = refusal(kind), "out_of_scope"
            return res
        if self.work is None:  # one folder per conversation: Claude Code finds a session to resume by its folder
            out_dir.mkdir(parents=True, exist_ok=True)
            self.work = Path(tempfile.mkdtemp(prefix="claude_", dir=out_dir)).resolve()
        (self.work / "state.json").unlink(missing_ok=True)

        def new_calls() -> None:
            try:
                calls = read_state(self.work, session)
            except json.JSONDecodeError:
                return  # caught the server mid-write; the next read has it
            for call in calls[len(res.tool_calls) :]:
                res.tool_calls.append(call)
                if on_tool:
                    on_tool(call)

        reply = self._stream(request, session, new_calls)
        new_calls()
        raise_if_not_ready(reply)
        res.answer, res.question = reply.get("result") or "", session.question
        if reply.get("is_error") or reply.get("subtype") != "success":
            res.stop_reason = reply.get("subtype", "error")
            res.answer = res.answer or f"Claude Code stopped early ({res.stop_reason}). Please try again."
        else:
            res.stop_reason = "asked_engineer" if session.question else "answer"
        if session.result:
            res.overall = session.result.get("overall")
        elif re.search(r"\b(PASS|FAIL)", res.answer):  # a verdict only from solve
            res.answer = NO_VERDICT + res.answer
        res.seconds = round(time.perf_counter() - t0, 1)
        return res

    def _stream(self, request: str, session: Session, on_result: Callable[[], None]) -> dict:
        """Run ``claude -p`` and return its final result event; ``on_result`` is called after each tool result."""
        find = "search_dvp" if session.retrieval else "list_dvp, then pick by title"
        cmd = claude_command(
            write_mcp_config(self.work, session.retrieval, session.user_text), self.model,
            SYSTEM_PROMPT.format(find=find) + RULES, "--output-format", "stream-json", "--verbose",
            *(["--resume", self.claude_session] if self.claude_session else []))  # fmt: skip
        reply: dict = {}
        timed_out = threading.Event()
        self.on_think()
        with open(self.work / "stderr.txt", "w+", encoding="utf-8", errors="replace") as err:
            try:
                proc = subprocess.Popen(cmd, cwd=self.work, env=claude_env(), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8")  # fmt: skip
            except FileNotFoundError:
                raise ClaudeNotReady(problem() or "the `claude` command could not be started") from None
            timer = threading.Timer(TIMEOUT, lambda: (timed_out.set(), proc.kill()))
            timer.start()
            try:
                with proc:
                    try:
                        proc.stdin.write(request)
                        proc.stdin.close()
                    except OSError:
                        pass  # it exited at once; stderr says why
                    for line in proc.stdout:
                        try:
                            event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        kind = event.get("type")
                        if kind == "system" and event.get("subtype") == "init":
                            self.claude_session, self.served_model = event["session_id"], event.get("model")
                            if any(s.get("status") == "failed" for s in event.get("mcp_servers", [])):
                                proc.kill()
                                raise RuntimeError("the DVP tools did not start; run `python -m dvp_copilot.mcp_server` "
                                                   "in this environment to see why")  # fmt: skip
                        elif kind == "user":  # tool results go back to Claude as user messages
                            on_result()
                            self.on_think()
                        elif kind == "result":
                            reply = event
            finally:
                timer.cancel()
            if timed_out.is_set():
                raise RuntimeError(f"Claude Code did not finish within {TIMEOUT // 60} minutes")
            if not reply:
                err.seek(0)
                raise RuntimeError(f"Claude Code ended without a reply (exit {proc.returncode}): {err.read()[-300:]}")
        return reply
