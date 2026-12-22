"""The DVP Copilot tools as an MCP server (stdio), for Claude Code (the app's Claude mode and the benchmark).

Same ``Session`` and the same validation as the local agent. After every call it writes the tool log and session
state to ``DVP_STATE``: the app shows the steps from it and the benchmark grades both arms from identical data.
env: DVP_RETRIEVAL=1|0 (search_dvp or list_dvp), DVP_STATE=<json path>, DVP_OUT=<run folder>."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError

from .run_clause import RUNS
from .schemas import Gauge
from .tools import Session

session = Session(retrieval=os.environ.get("DVP_RETRIEVAL", "1") == "1",
                  out_dir=Path(os.environ.get("DVP_OUT", RUNS / "mcp")),
                  user_text=os.environ.get("DVP_USER_TEXT") if os.environ.get("DVP_GUARDRAILS", "1") != "0" else None)  # fmt: skip
calls: list[dict] = []
server = MCPServer("dvp")


def call(name: str, args: dict) -> str:
    try:
        out = session.call(name, args)
    except ValidationError as e:
        out = {"error": f"invalid arguments for {name}: {e.errors(include_url=False)}"}
    calls.append({"tool": name, "arguments": args, "result": out})
    if state := os.environ.get("DVP_STATE"):
        s = {"result": session.result, "question": session.question, "pending": [asdict(n) for n in session.pending],
             "solved_spec": session.solved_spec.model_dump() if session.solved_spec else None}  # fmt: skip
        Path(state).write_text(
            json.dumps({"calls": calls, "session": s}, indent=2, default=str), encoding="utf-8"
        )
    return json.dumps(out, default=str)


DESC = {n: d for n, (_, d) in session.tools().items()}


def get_clause(clause_id: str) -> str:
    return call("get_clause", {"clause_id": clause_id})


def load_model(name: str = "frame_beam") -> str:
    return call("load_model", {"name": name})


def apply_load_case(
    clause_id: str,
    inputs: dict[str, float | str] | None = None,
    gauges: dict[str, Gauge] | None = None,
    material: str | None = None,
) -> str:
    """inputs: engineer inputs the clause requires, by name, e.g. {"rated_luggage_mass": 10} (kg).
    gauges: tube changes the engineer asked for, by group (head, top, down, cradle, seat_rail, seat_stay, cross),
    e.g. {"down": {"od": 32, "t": 2.6}} in mm. material: only if the engineer asked for another one."""
    args = {"clause_id": clause_id, "inputs": inputs or {}, "material": material,
            "gauges": {g: (v.model_dump() if isinstance(v, Gauge) else v) for g, v in (gauges or {}).items()}}  # fmt: skip
    return call("apply_load_case", args)


def run_checks() -> str:
    return call("run_checks", {})


def solve() -> str:
    return call("solve", {})


def ask_engineer(question: str) -> str:
    return call("ask_engineer", {"question": question})


def surrogate_estimate(
    clause_id: str, gauges: dict[str, Gauge] | None = None, inputs: dict[str, float] | None = None
) -> str:
    """gauges: candidate tube sizes by group, e.g. {"down": {"od": 32, "t": 2.4}} in mm (keep the OD; only the
    wall thickness is in the trained range). inputs: engineer inputs the clause requires, as for apply_load_case."""
    args = {"clause_id": clause_id, "inputs": inputs or {},
            "gauges": {g: (v.model_dump() if isinstance(v, Gauge) else v) for g, v in (gauges or {}).items()}}  # fmt: skip
    return call("surrogate_estimate", args)


def search_dvp(query: str) -> str:
    return call("search_dvp", {"query": query})


def list_dvp() -> str:
    return call("list_dvp", {})


for fn in (
    search_dvp,
    list_dvp,
    get_clause,
    load_model,
    apply_load_case,
    run_checks,
    solve,
    surrogate_estimate,
    ask_engineer,
):
    if fn.__name__ in DESC:  # retrieval off: list_dvp instead of search_dvp, as in the local arm
        server.add_tool(
            fn, name=fn.__name__, description=DESC[fn.__name__] + ("\n" + fn.__doc__ if fn.__doc__ else "")
        )


if __name__ == "__main__":
    server.run()
