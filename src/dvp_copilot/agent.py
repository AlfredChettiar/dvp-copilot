"""Agent loop: the LLM plans with tool calls; tested tools do the engineering."""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from .backends import Backend
from .scope import refusal, unsupported
from .tools import Session

MAX_TOOL_CALLS = 12
VERDICT_NUDGE = (
    "No solve has run in this request, so there is no PASS or FAIL. Either call apply_load_case and "
    "solve for the chosen design, or answer without a verdict and say the numbers are surrogate estimates."
)
NO_VERDICT = (
    "No verdict: nothing was solved in this request; any numbers below are estimates, not FE results.\n\n"
)
EMPTY_NUDGE = (
    "Your reply was empty. Handle my last request now: call the tools it needs, following the rules."
)

SYSTEM_PROMPT = """You are DVP Copilot, an assistant to a CAE durability engineer. You set up and run durability \
checks on a motorcycle frame beam model by calling tools. Rules:
1. Always find the governing DVP clause first ({find}), then read it with get_clause. Quote its id in your answer.
2. Loads and constraints come only from the clause. Never invent a magnitude, direction, material, gauge or \
constraint. You may only pass engineer inputs the clause lists as required, and tube gauge or material changes \
the engineer explicitly asked for. If the request already states a required input (for example a rated mass), \
pass it in apply_load_case inputs under the name get_clause gives instead of asking again.
3. If a required input is missing or rejected, the request is ambiguous, or no clause fits, call ask_engineer with \
one clear question and stop. Do not guess. When asking for an input, name it, its unit and its valid range. If apply_load_case returns status blocked, \
nothing was staged: ask the engineer about the problems it lists; never work around them.
4. Then call apply_load_case and solve. If a check fails, you may fix your own tool arguments and retry at most \
twice; otherwise report the failure.
5. You never write solver deck text. Only call tools. Every clause is a static strength or stiffness check: never present a clause's verdict as an answer to a different question (fatigue life, frequencies, buckling).
6. Final answer, short: clause id and title, load case summary, check results, key results (max von Mises in \
MPa, max displacement in mm), PASS/FAIL against each acceptance criterion, and any assumptions.
7. For "what if" questions over tube wall thicknesses (which gauge still passes), you may screen candidates with \
surrogate_estimate, then confirm the chosen one with apply_load_case and solve. Only solve gives PASS/FAIL. Say \
which numbers came from the surrogate and which from the solver."""


@dataclass
class AgentResult:
    request: str
    backend: str
    retrieval: bool
    answer: str = ""
    question: str | None = None
    clause_id: str | None = None
    overall: str | None = None
    stop_reason: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    seconds: float = 0.0
    trace_file: str | None = None


def run_agent(
    request: str,
    backend: Backend,
    retrieval: bool = True,
    history: list[dict] | None = None,
    session: Session | None = None,
    trace_dir: Path | None = None,
    on_tool: Callable[[dict], None] | None = None,
) -> tuple[AgentResult, list[dict], Session]:
    """Run one request to a final answer, a question for the engineer, or the tool-call limit.

    Returns the result, the message history (to continue after the engineer answers) and the tool session.
    ``on_tool`` is called with each tool call and its result as it happens (the app's live trace).
    """
    session = session or Session(retrieval=retrieval)
    find = "search_dvp" if retrieval else "list_dvp, then pick by title"
    messages = history or [{"role": "system", "content": SYSTEM_PROMPT.format(find=find)}]
    messages.append({"role": "user", "content": request})
    if (
        os.environ.get("DVP_GUARDRAILS", "1") != "0"
    ):  # DVP_GUARDRAILS=0 reproduces the M4 (unguarded) behaviour
        session.user_text = f"{session.user_text or ''}\n{request}".strip()  # plans are checked against this
    res = AgentResult(request=request, backend=backend.name, retrieval=retrieval)
    t0 = time.perf_counter()
    invalid_retry_used = empty_retry_used = verdict_nudge_used = False
    if kind := unsupported(request):  # decided in code: BM25 always returns some clause
        res.answer, res.stop_reason = refusal(kind), "out_of_scope"
    while not res.stop_reason:
        turn = backend.chat(messages, session.schemas())
        messages.append(
            {"role": "assistant", "content": turn.content,
             "tool_calls": [{"function": {"name": c.name, "arguments": c.arguments}} for c in turn.tool_calls]}
        )  # fmt: skip
        if not turn.tool_calls and not turn.content.strip() and not empty_retry_used:
            # qwen3 sometimes returns nothing on a follow-up request in a long conversation: nudge once
            empty_retry_used = True
            messages.append({"role": "user", "content": EMPTY_NUDGE})
            continue
        if not turn.tool_calls:
            if session.result is None and re.search(
                r"\b(PASS|FAIL)", turn.content
            ):  # a verdict only from solve
                if not verdict_nudge_used:
                    verdict_nudge_used = True
                    messages.append({"role": "user", "content": VERDICT_NUDGE})
                    continue
                turn.content = NO_VERDICT + turn.content
            res.answer, res.stop_reason = turn.content, "answer"
            break
        stop = None
        for call in turn.tool_calls:
            if len(res.tool_calls) >= MAX_TOOL_CALLS:
                stop = "tool_call_limit"
                break
            entry = {"tool": call.name, "arguments": call.arguments}
            try:
                output = session.call(call.name, call.arguments)
            except ValidationError as e:
                output = {"error": f"invalid arguments for {call.name}: {e.errors(include_url=False)}"}
                if invalid_retry_used:
                    stop = "invalid_tool_call"
                invalid_retry_used = True
            entry["result"] = output
            res.tool_calls.append(entry)
            if on_tool:
                on_tool(entry)
            messages.append(
                {"role": "tool", "content": json.dumps(output, default=str), "tool_name": call.name}
            )
            if (
                call.name == "apply_load_case"
                and isinstance(output, dict)
                and output.get("status") == "staged"
            ):
                res.clause_id = output["clause_id"]
            if session.question:
                stop = "asked_engineer"
            if isinstance(output, dict) and output.get("fatal"):
                stop, res.answer = "tool_error", output["error"]
            if isinstance(output, dict) and output.get("out_of_scope"):
                stop, res.answer = "out_of_scope", output["message"]
            if stop:
                break
        if stop:
            res.stop_reason = stop
            res.question = session.question
            break
    if session.result:
        res.overall = session.result.get("overall")
    res.seconds = round(time.perf_counter() - t0, 1)
    if trace_dir:
        trace_dir.mkdir(parents=True, exist_ok=True)
        path = trace_dir / f"trace_{time.strftime('%Y%m%d-%H%M%S')}_{time.perf_counter_ns() % 10**6:06d}.json"
        path.write_text(json.dumps({"result": res.__dict__, "messages": messages}, indent=2, default=str))
        res.trace_file = str(path)
    return res, messages, session
