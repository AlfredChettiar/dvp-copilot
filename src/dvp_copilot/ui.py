"""Chat state for the Streamlit app, kept out of the page so it can be tested with the scripted backend."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .agent import AgentResult, run_agent
from .backends import Backend
from .backends.claude import ClaudeBackend
from .inputs import InputError
from .run_clause import RUNS
from .schemas import LoadCaseSpec
from .tools import Session


@dataclass
class Solved:
    """One solved load case, for the results panel."""

    clause_id: str
    spec: LoadCaseSpec
    result: dict[str, Any]


@dataclass
class Conversation:
    backend: Backend | ClaudeBackend
    retrieval: bool = True
    out_dir: Path = RUNS / "app"
    chat: list[dict] = field(default_factory=list)  # {"role": "user" | "assistant", "content": str}
    traces: list[list[dict]] = field(default_factory=list)  # tool calls per agent run
    solved: list[Solved] = field(default_factory=list)
    history: list[dict] | None = None
    session: Session | None = None

    def __post_init__(self) -> None:
        self.session = self.session or Session(retrieval=self.retrieval, out_dir=self.out_dir)

    def send(self, text: str, on_tool: Callable[[dict], None] | None = None) -> AgentResult | None:
        """Handle one engineer message. Returns the agent result, or None when the message was an input that
        did not pass the check (it is answered here, without calling the LLM)."""
        s = self.session
        self.chat.append({"role": "user", "content": text})
        message = text
        if s.question and s.pending:  # the agent asked for clause inputs: parse and check them in code
            values = []
            for need in s.pending:
                try:
                    values.append(f"{need.name} = {need.parse(text):g} {need.unit}")
                except InputError as e:
                    self.chat.append({"role": "assistant", "content": f"Not accepted: {e}"})
                    return None
            message = (
                "Engineer inputs (checked): "
                + "; ".join(values)
                + ". Use these values in apply_load_case inputs."
            )
        s.question, s.result = None, None  # a verdict belongs to this run only
        if isinstance(self.backend, ClaudeBackend):  # Claude Code runs its own loop and keeps the history
            res = self.backend.run(message, s, self.out_dir, on_tool)
        else:
            res, self.history, self.session = run_agent(
                message, self.backend, self.retrieval, self.history, s, self.out_dir, on_tool
            )
        self.traces.append(res.tool_calls)
        if res.question:
            reply = res.question
            if self.session.pending:
                reply += "\n\nExpected: " + " ".join(n.expected() for n in self.session.pending)
        else:
            reply = (
                res.answer
                or "The model returned no answer. Please rephrase the request or start a new conversation."
            )
        self.chat.append({"role": "assistant", "content": reply})
        if res.overall and self.session.spec and self.session.result:
            self.solved.append(Solved(self.session.spec.clause_id, self.session.spec, self.session.result))
        return res
