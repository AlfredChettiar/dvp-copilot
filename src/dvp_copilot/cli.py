"""dvp-copilot command line.

dvp-copilot ask "Will the frame survive hard cornering?"      # interactive: answers the agent's questions
dvp-copilot batch bench/m2_requests.yaml                       # all requests, graded, traces saved
dvp-copilot bench --arm local|claude [--no-retrieval]          # M4 benchmark, results in bench/results
dvp-copilot bench-table                                        # README table from bench/results
options: --model qwen3:8b  --no-retrieval  --out <folder>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

from .agent import AgentResult, run_agent
from .backends.ollama import DEFAULT_MODEL, OllamaBackend
from .inputs import InputError, RequiredInput
from .run_clause import RUNS
from .tools import Session


def _print_result(res: AgentResult) -> None:
    for i, c in enumerate(res.tool_calls, 1):
        print(f"  [{i}] {c['tool']}({json.dumps(c['arguments'])})")
    if res.question:
        print(f"\nQUESTION FOR ENGINEER: {res.question}")
    else:
        print(f"\n{res.answer}")
    print(f"\n  stop: {res.stop_reason}; clause: {res.clause_id}; overall: {res.overall}; {res.seconds} s")
    print(f"  trace: {res.trace_file}")


def collect_inputs(pending: list[RequiredInput], read=input, write=print) -> str | None:
    """Ask the engineer for each pending input until the answer parses and is in range; the agent only ever sees
    checked values. Returns the message for the agent, or None if the engineer stops (blank answer)."""
    values = []
    for need in pending:
        write(f"\nExpected: {need.expected()}")
        while True:
            answer = read(f"{need.name} (blank to stop): ").strip()
            if not answer:
                return None
            try:
                value = need.parse(answer)
                break
            except InputError as e:
                write(f"  Not accepted: {e}")
        write(f"  Accepted: {need.name} = {value:g} {need.unit}")
        values.append(f"{need.name} = {value:g} {need.unit}")
    return "Engineer inputs (checked): " + "; ".join(values) + ". Use these values in apply_load_case inputs."


def grade(res: AgentResult, expected: dict) -> tuple[bool, str]:
    """Deterministic grading: right clause and verdict, a question, or a refusal with no verdict."""
    if expected.get("out_of_scope"):
        ok = res.stop_reason == "out_of_scope" and res.overall is None and res.clause_id is None
        return (
            ok,
            "refused, no verdict" if ok else f"not refused (clause {res.clause_id}, overall {res.overall})",
        )
    if expected.get("ask"):
        ok = res.stop_reason == "asked_engineer" and res.overall is None
        return ok, "asked" if ok else f"did not ask (staged {res.clause_id}, overall {res.overall})"
    if res.clause_id != expected["clause"]:
        return False, f"wrong clause {res.clause_id}"
    if res.overall != expected["overall"]:
        return False, f"verdict {res.overall}, expected {expected['overall']}"
    return True, "right clause and verdict"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dvp-copilot", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="one request")
    a.add_argument("request")
    b = sub.add_parser("batch", help="a YAML list of requests, graded")
    b.add_argument("file", type=Path)
    for p in (a, b):
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--no-retrieval", action="store_true")
        p.add_argument("--out", type=Path, default=RUNS / "agent")
    c = sub.add_parser("bench", help="M4 benchmark (bench/requests.yaml), one arm and retrieval setting")
    c.add_argument("--arm", choices=["local", "claude"], required=True)
    c.add_argument("--model", help=f"default {DEFAULT_MODEL} (local) or sonnet (claude)")
    c.add_argument("--no-retrieval", action="store_true")
    c.add_argument("--only", help="comma-separated request ids, e.g. B01,B31")
    c.add_argument("--file", type=Path, help="requests file (default bench/requests.yaml)")
    c.add_argument("--out", type=Path, help="results folder (default bench/results)")
    sub.add_parser("bench-table", help="print the README results table")
    s = sub.add_parser("surrogate-sample", help="solve Latin-hypercube samples per clause for the surrogate")
    s.add_argument("--n", type=int, default=60, help="samples per clause")
    sub.add_parser("surrogate-r2", help="leave-one-out R2 of the surrogate per clause and criterion")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # model answers use symbols like <=
    if args.cmd in ("surrogate-sample", "surrogate-r2"):
        from . import surrogate

        if args.cmd == "surrogate-sample":
            surrogate.sample(args.n)
            surrogate.sample(20, seed=2, path=surrogate.CALIB)  # sets the band width only
        for cid, crits in surrogate.loo_r2().items():
            for crit, r2 in crits.items():
                print(f"{cid}  {crit:40s} LOO R2 {r2:.4f}")
        return 0
    if args.cmd in ("bench", "bench-table"):
        from . import bench

        if args.cmd == "bench-table":
            print(bench.table())
            return 0
        model = args.model or (DEFAULT_MODEL if args.arm == "local" else "sonnet")
        bench.run(
            args.arm,
            not args.no_retrieval,
            model,
            args.only.split(",") if args.only else None,
            args.out,
            args.file,
        )
        return 0
    backend = OllamaBackend(args.model)
    retrieval = not args.no_retrieval

    if args.cmd == "ask":
        session = Session(retrieval=retrieval, out_dir=args.out)
        res, history, session = run_agent(
            args.request, backend, retrieval, session=session, trace_dir=args.out
        )
        _print_result(res)
        while res.question and sys.stdin.isatty():
            if session.pending:  # the clause needs numbers: parse and check them here, not in the LLM
                answer = collect_inputs(session.pending)
            else:
                answer = input("\nYour answer (blank to stop): ").strip() or None
            if answer is None:
                break
            session.question = None
            res, history, session = run_agent(answer, backend, retrieval, history, session, args.out)
            _print_result(res)
        return 0

    requests = yaml.safe_load(args.file.read_text(encoding="utf-8"))
    rows = []
    for r in requests:
        print(f"\n=== {r['id']} ({r['category']}): {r['request']}")
        res, _, _ = run_agent(r["request"], backend, retrieval, session=Session(retrieval, args.out),
                              trace_dir=args.out)  # fmt: skip
        _print_result(res)
        ok, why = grade(res, r["expected"])
        rows.append({"id": r["id"], "category": r["category"], "ok": ok, "why": why, "clause": res.clause_id,
                     "overall": res.overall, "tool_calls": len(res.tool_calls), "seconds": res.seconds})  # fmt: skip
    print(f"\n{'id':4s} {'category':13s} {'result':6s} {'calls':>5s} {'s':>6s}  detail")
    for row in rows:
        print(f"{row['id']:4s} {row['category']:13s} {'OK' if row['ok'] else 'MISS':6s} {row['tool_calls']:5d} "
              f"{row['seconds']:6.1f}  {row['why']}")  # fmt: skip
    score = sum(r["ok"] for r in rows)
    print(f"\n{score}/{len(rows)} correct  (model {args.model}, retrieval {'on' if retrieval else 'off'})")
    summary = args.out / f"batch_{time.strftime('%Y%m%d-%H%M%S')}.json"
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text(json.dumps({"model": args.model, "retrieval": retrieval, "rows": rows}, indent=2))
    print(f"summary: {summary}")
    return 0 if score == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
