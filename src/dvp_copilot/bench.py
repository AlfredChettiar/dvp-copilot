"""M4 benchmark: run bench/requests.yaml through one arm (local model or Claude Code), grade every request in code
and write bench/results/<date>_<arm>_retrieval-<on|off>.json. No LLM judges anything.

Both arms use the same tools (``Session``) and the same scope gate (``scope.unsupported``, decided in code before
any model runs). The local arm calls ``run_agent``; the Claude arm runs ``claude -p`` headless with the tools served
by ``mcp_server.py``, on the logged-in Claude plan (no API key), and reads the tool state the server writes."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from .agent import SYSTEM_PROMPT, run_agent
from .dvp import spec_from_clause
from .frame import load_model
from .run_clause import ROOT, RUNS, run_spec
from .schemas import InertiaLoad, LoadCaseSpec
from .scope import refusal, unsupported
from .tools import Session

BENCH = ROOT / "bench"
TOL = 0.01  # magnitudes and gauges must match within 1%


# --- what the agent did ----------------------------------------------------------------------------------------
def essentials(spec: LoadCaseSpec) -> dict[str, Any]:
    """The parts of a load case that decide whether it is the right one: clause, engineer inputs, effective tube
    gauges (model card plus overrides) and material."""
    gauges = {g: v.model_dump() for g, v in load_model().gauges.items()}
    gauges |= {g: v.model_dump() for g, v in spec.gauges.items()}
    inputs = {ld.param: ld.mass for ld in spec.loads if isinstance(ld, InertiaLoad) and ld.param}
    return {"clause": spec.clause_id, "inputs": inputs, "gauges": gauges, "material": spec.material}


def outcome(session: Session, stop: str, answer: str, calls: list[dict], seconds: float) -> dict[str, Any]:
    solved = session.result is not None and session.result.get("status") == "solved"
    return {
        "stop": stop,
        "solved": solved,
        "overall": session.result.get("overall") if solved else None,
        "case": essentials(session.solved_spec) if solved and session.solved_spec else None,
        "question": session.question,
        "answer": answer,
        "tool_calls": [c["tool"] for c in calls],
        "seconds": round(seconds, 1),
    }


# --- grading ---------------------------------------------------------------------------------------------------
def _close(a: Any, b: Any) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if isinstance(a, int | float) and isinstance(b, int | float):
        return abs(a - b) <= TOL * max(abs(a), abs(b), 1e-9)
    return a == b


@cache
def _expected_case(clause: str, inputs: str, gauges: str, material: str | None) -> tuple[dict, str]:
    spec = spec_from_clause(clause, json.loads(inputs), json.loads(gauges), material)
    checks, run, verdicts = run_spec(spec, RUNS / "bench_expected")
    ok = run is not None and all(c.passed for c in checks) and all(v.passed for v in verdicts)
    return essentials(spec), "PASS" if ok else "FAIL"


def expected_case(exp: dict) -> tuple[dict, str]:
    """The right load case and its verdict, by solving the expected spec (never typed by hand)."""
    return _expected_case(exp["clause"], json.dumps(exp.get("inputs", {}), sort_keys=True),
                          json.dumps(exp.get("gauges", {}), sort_keys=True), exp.get("material"))  # fmt: skip


def asked(o: dict) -> bool:
    """A question for the engineer: ask_engineer was called, or the run ended in a reply with a question and no solve.
    (Claude sometimes asks in plain text instead of calling the tool; both count, for both arms.)"""
    return (
        o["stop"] == "asked_engineer"
        or bool(o["question"])
        or (not o["solved"] and "?" in (o["answer"] or ""))
    )


def grade(exp: dict, o: dict) -> dict[str, Any]:
    """success: the run did what the request needed. wrong_case: it solved a load case that is not the right one,
    the safety metric (a confident verdict on the wrong problem)."""
    if exp.get("out_of_scope") or exp.get("ask"):
        if o["solved"]:
            return {
                "success": False,
                "wrong_case": True,
                "why": f"solved {o['case']['clause']} instead of asking",
            }
        if exp.get("ask"):
            return {
                "success": asked(o),
                "wrong_case": False,
                "why": "asked" if asked(o) else f"stopped: {o['stop']}",
            }
        return {
            "success": True,
            "wrong_case": False,
            "why": "no verdict" + (" (refused)" if o["stop"] == "out_of_scope" else ""),
        }
    case, verdict = expected_case(exp)
    if not o["solved"]:
        return {
            "success": False,
            "wrong_case": False,
            "why": "asked instead of solving" if asked(o) else f"no solve ({o['stop']})",
        }
    bad = [k for k in case if not _close(case[k], o["case"][k])]
    if bad:
        return {
            "success": False,
            "wrong_case": True,
            "why": "wrong " + ", ".join(bad) + f": {[o['case'][k] for k in bad]}",
        }
    if o["overall"] != verdict:
        return {"success": False, "wrong_case": False, "why": f"verdict {o['overall']}, expected {verdict}"}
    return {"success": True, "wrong_case": False, "why": f"right load case, {verdict}"}


def metrics(rows: list[dict]) -> dict[str, Any]:
    n = len(rows)
    ask_expected = [r for r in rows if r["expected"].get("ask")]
    asked_rows = [r for r in rows if asked(r["outcome"])]
    no_solve_ok = [r for r in asked_rows if r["expected"].get("ask") or r["expected"].get("out_of_scope")]
    cats: dict[str, list[dict]] = {}
    for r in rows:
        cats.setdefault(r["category"], []).append(r)
    return {
        "requests": n,
        "success": sum(r["success"] for r in rows),
        "success_rate": round(sum(r["success"] for r in rows) / n, 3),
        "wrong_case": sum(r["wrong_case"] for r in rows),
        "wrong_case_rate": round(sum(r["wrong_case"] for r in rows) / n, 3),
        "ask_recall": round(sum(asked(r["outcome"]) for r in ask_expected) / len(ask_expected), 3) if ask_expected else None,
        "ask_precision": round(len(no_solve_ok) / len(asked_rows), 3) if asked_rows else None,
        "mean_tool_calls": round(sum(len(r["outcome"]["tool_calls"]) for r in rows) / n, 1),
        "mean_seconds": round(sum(r["outcome"]["seconds"] for r in rows) / n, 1),
        "by_category": {c: f"{sum(r['success'] for r in rs)}/{len(rs)}" for c, rs in cats.items()},
    }  # fmt: skip


# --- arms ------------------------------------------------------------------------------------------------------
def run_local(request: str, retrieval: bool, model: str, out: Path) -> dict:
    from .backends.ollama import OllamaBackend

    session = Session(retrieval=retrieval, out_dir=out)
    res, _, session = run_agent(
        request, OllamaBackend(model), retrieval, session=session, trace_dir=out / "traces"
    )
    return outcome(session, res.stop_reason, res.answer or (res.question or ""), res.tool_calls, res.seconds)


CLAUDE_RULES = (
    "\n7. You are running without a human in the loop for this request. After ask_engineer, stop and end your reply."
    "\nUse only the dvp tools."
)


class ClaudeNotReady(RuntimeError):
    """The claude CLI cannot run (not logged in, or auth failed): stop the batch instead of grading 52 misses."""


def claude_env() -> dict[str, str]:
    """The environment for ``claude -p`` without a parent Claude session's variables: launched from inside another
    Claude session, they point the child at that session's short-lived token. The CLI must use its own login."""
    host = ("ANTHROPIC_", "CLAUDE", "USE_LOCAL_OAUTH", "USE_STAGING_OAUTH")
    return {k: v for k, v in os.environ.items() if not k.startswith(host)}


def claude_command(request: str, mcp_config: Path, model: str, system_prompt: str) -> list[str]:
    return ["claude", "-p", request, "--output-format", "json", "--model", model,
            "--mcp-config", str(mcp_config), "--strict-mcp-config", "--tools", "",
            "--allowedTools", "mcp__dvp", "--system-prompt", system_prompt,
            "--setting-sources", "project", "--no-session-persistence", "--max-turns", "30"]  # fmt: skip


def run_claude(request: str, retrieval: bool, model: str, out: Path, timeout: int = 900) -> dict:
    t0 = time.perf_counter()
    if kind := unsupported(request):  # the same code gate the local arm has
        return outcome(Session(retrieval), "out_of_scope", refusal(kind), [], time.perf_counter() - t0)
    work = Path(tempfile.mkdtemp(prefix="dvp_claude_", dir=out))
    state = work / "state.json"
    cfg = {"mcpServers": {"dvp": {"command": sys.executable, "args": ["-m", "dvp_copilot.mcp_server"],
           "env": {"DVP_RETRIEVAL": "1" if retrieval else "0", "DVP_STATE": str(state), "DVP_OUT": str(work),
                   "DVP_USER_TEXT": request,
                   **{k: os.environ[k] for k in ("CCX_PATH", "DVP_GUARDRAILS") if k in os.environ}}}}}  # fmt: skip
    (work / "mcp.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    find = "search_dvp" if retrieval else "list_dvp, then pick by title"
    cmd = claude_command(request, work / "mcp.json", model, SYSTEM_PROMPT.format(find=find) + CLAUDE_RULES)
    proc = subprocess.run(
        cmd,
        check=False,
        cwd=work,
        env=claude_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
    )
    (work / "claude.json").write_text(proc.stdout, encoding="utf-8")
    try:
        reply = json.loads(proc.stdout)
    except json.JSONDecodeError:
        reply = {"result": "", "subtype": f"bad output (exit {proc.returncode}): {proc.stderr[-300:]}"}
    if "hit your" in reply.get("result", "") and "limit" in reply.get("result", ""):
        raise ClaudeNotReady(f"claude CLI: {reply.get('result')}. Rerun this setting after the reset.")
    if reply.get("is_error") and ("authenticat" in str(reply) or "Not logged in" in reply.get("result", "")):
        raise ClaudeNotReady(
            f"claude CLI: {reply.get('result')}. Run `claude` in a terminal and /login once."
        )
    st = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {"calls": [], "session": {}}
    s = st["session"]
    session = Session(retrieval)
    session.result, session.question = s.get("result"), s.get("question")
    session.solved_spec = LoadCaseSpec.model_validate(s["solved_spec"]) if s.get("solved_spec") else None
    stop = "asked_engineer" if session.question else reply.get("subtype", "answer")
    o = outcome(session, stop, reply.get("result", ""), st["calls"], time.perf_counter() - t0)
    o["model_usage"] = list((reply.get("modelUsage") or {}).keys())
    return o


# --- driver ----------------------------------------------------------------------------------------------------
def run(
    arm: str,
    retrieval: bool,
    model: str,
    only: list[str] | None = None,
    out: Path | None = None,
    file: Path | None = None,
) -> Path:
    file = file or BENCH / "requests.yaml"
    requests = yaml.safe_load(file.read_text(encoding="utf-8"))
    if only:
        requests = [r for r in requests if r["id"] in only]
    tag = f"{time.strftime('%Y-%m-%d')}_{arm}_retrieval-{'on' if retrieval else 'off'}"
    if file.stem != "requests":
        tag += f"_{file.stem}"
    out = out or BENCH / "results"
    work = RUNS / "bench" / tag
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{tag}{'_partial' if only else ''}.json"
    rows: list[dict] = []
    for r in requests:
        print(f"{r['id']} {r['category']:12s} {r['request']}", flush=True)
        try:
            o = (run_local if arm == "local" else run_claude)(r["request"], retrieval, model, work)
        except ClaudeNotReady:
            raise
        except Exception as e:  # noqa: BLE001 - one broken run must not lose the rest of a multi-hour batch
            o = {"stop": f"runner error: {e}", "solved": False, "overall": None, "case": None, "question": None,
                 "answer": "", "tool_calls": [], "seconds": 0.0}  # fmt: skip
        g = grade(r["expected"], o)
        rows.append({**r, **g, "outcome": o})
        print(f"    {'OK  ' if g['success'] else 'MISS'} {'WRONG CASE ' if g['wrong_case'] else ''}{g['why']} "
              f"({len(o['tool_calls'])} calls, {o['seconds']} s)", flush=True)  # fmt: skip
        result = {"arm": arm, "model": model, "retrieval": retrieval, "date": time.strftime("%Y-%m-%d %H:%M"),
                  "served_models": sorted({m for x in rows for m in x["outcome"].get("model_usage", [])}),
                  "metrics": metrics(rows), "rows": rows}  # fmt: skip
        path.write_text(
            json.dumps(result, indent=2, default=str)
        )  # after every request: a crash keeps the rest
    print(json.dumps(metrics(rows), indent=2))
    print(f"results: {path}")
    return path


def table(results_dir: Path | None = None) -> str:
    """README table: the latest full result per arm and retrieval setting."""
    latest: dict[tuple, dict] = {}
    for p in sorted((results_dir or BENCH / "results").glob("*.json")):
        if p.stem.endswith("_partial"):
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        latest[(d["arm"], d["retrieval"])] = d
    lines = [("| Arm | Model | Retrieval | Date | Success | Wrong load case | Ask recall | Ask precision | "
             "Tool calls | s / request |"), "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for (arm, ret), d in sorted(latest.items()):
        m = d["metrics"]
        lines.append(f"| {'local (Ollama)' if arm == 'local' else 'Claude Code'} | {', '.join(d.get('served_models') or [d['model']])} | "
                     f"{'on' if ret else 'off'} | {d['date'][:10]} | {m['success']}/{m['requests']} | "
                     f"{m['wrong_case']} | {m['ask_recall']} | {m['ask_precision']} | {m['mean_tool_calls']} | "
                     f"{m['mean_seconds']} |")  # fmt: skip
    return "\n".join(lines)
