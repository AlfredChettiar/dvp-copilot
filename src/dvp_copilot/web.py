"""Demo web app: a Starlette server for app/web/ (3D results viewer on the left, the agent's live steps and a
results summary on the right). Run:  python -m dvp_copilot.web   then open http://localhost:8600

Live mode runs the agent on Ollama. Claude mode lets Claude Code plan, on its own login (``backends/claude.py``;
``DVP_CLAUDE_MODEL`` picks the model). Replay mode plays a scripted tool plan per example (the steps qwen3:8b
takes in live runs) with a short pause per model turn; the tools, checks and CalculiX solve still run for real.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .backends import AssistantTurn, ToolCall, claude
from .backends.scripted import ScriptedBackend
from .dvp import clauses, get_clause, materials
from .frame import ROOT, load_model
from .inputs import RequiredInput
from .plot import field_data, model_data
from .run_clause import RUNS
from .schemas import Acceptance, InertiaLoad
from .scope import UNSUPPORTED
from .ui import Conversation

WEB = ROOT / "app" / "web"
OUT = Path(os.environ.get("DVP_APP_OUT", RUNS / "web"))  # run.bat points this at its results folder
CLAUDE_MODEL = os.environ.get("DVP_CLAUDE_MODEL", claude.DEFAULT_MODEL)
REPLAY_PAUSE = float(os.environ.get("DVP_REPLAY_PAUSE", "1.2"))  # seconds per model turn in replay mode


def _t(*calls, content: str = "") -> AssistantTurn:
    return AssistantTurn(content, [ToolCall(n, a) for n, a in calls])


TOP_38 = {"top": {"od": 38.0, "t": 3.2}}
# Each demo: what the engineer types (in order) and the model turns replayed for it.
DEMOS: dict[str, dict] = {
    "passes": {
        "label": "Passes",
        "about": "A clause found from a plain-English request, solved, and passed against its stress limit.",
        "messages": ["Will the frame survive hard cornering?"],
        "turns": [
            _t(("search_dvp", {"query": "frame survive hard cornering"})),
            _t(("get_clause", {"clause_id": "DVP-FR-03"})),
            _t(("load_model", {})),
            _t(("apply_load_case", {"clause_id": "DVP-FR-03"})),
            _t(("run_checks", {})),
            _t(("solve", {})),
            _t(content="DVP-FR-03 (cornering, 1.0 g lateral) passes: the peak stress stays under yield/1.5."),
        ],
    },
    "needs_input": {
        "label": "Needs an input",
        "about": "The clause needs a value the request does not give, so the agent asks instead of guessing.",
        "messages": [
            "Check the rear subframe for the pillion and luggage overload case",
            "The rated luggage mass is 5 kg",
        ],
        "turns": [
            _t(("search_dvp", {"query": "rear subframe pillion luggage overload"})),
            _t(("get_clause", {"clause_id": "DVP-FR-04"})),
            _t(
                (
                    "ask_engineer",
                    {"question": "DVP-FR-04 needs the rated luggage mass. What is it, in kg (0.5 to 50)?"},
                )
            ),
            _t(("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 5}})),
            _t(("run_checks", {})),
            _t(("solve", {})),
            _t(content="DVP-FR-04 with 5 kg rated luggage passes."),
        ],
    },
    "fails": {
        "label": "Fails",
        "about": "A stiffness check that the baseline frame fails, with the numbers that show why.",
        "messages": ["Check the steering head lateral stiffness"],
        "turns": [
            _t(("search_dvp", {"query": "steering head lateral stiffness"})),
            _t(("get_clause", {"clause_id": "DVP-FR-05"})),
            _t(("apply_load_case", {"clause_id": "DVP-FR-05"})),
            _t(("run_checks", {})),
            _t(("solve", {})),
            _t(content="DVP-FR-05 fails: the head deflects more sideways than the 8.5 mm limit."),
        ],
    },
    "fix_it": {
        "label": "Fix it",
        "about": "The same check with a thicker top tube the engineer asked for: screened, solved, passed.",
        "messages": [
            "Run the steering head lateral stiffness check again with the top tube at 38 mm OD x 3.2 mm wall"
        ],
        "turns": [
            _t(("search_dvp", {"query": "steering head lateral stiffness top tube"})),
            _t(("get_clause", {"clause_id": "DVP-FR-05"})),
            _t(("surrogate_estimate", {"clause_id": "DVP-FR-05", "gauges": TOP_38})),
            _t(("apply_load_case", {"clause_id": "DVP-FR-05", "gauges": TOP_38})),
            _t(("run_checks", {})),
            _t(("solve", {})),
            _t(content="With the 38 x 3.2 mm top tube, DVP-FR-05 passes."),
        ],
    },
    "out_of_scope": {
        "label": "Out of scope",
        "about": "A fatigue question: refused in code, because a static check cannot answer it.",
        "messages": ["Can you tell me the fatigue life of this model?"],
        "turns": [],
    },
}

STEP = {  # tool -> (what it is doing, in plain words)
    "search_dvp": "Searching the DVP for the governing clause",
    "list_dvp": "Listing the DVP clauses",
    "get_clause": "Reading the clause",
    "load_model": "Loading the frame model",
    "apply_load_case": "Setting up the load case from the clause",
    "run_checks": "Running the pre-solve model checks",
    "solve": "Building the deck and solving in CalculiX",
    "surrogate_estimate": "Quick surrogate screen before solving",
    "ask_engineer": "Asking the engineer for a missing input",
}


def step_view(entry: dict) -> dict:
    """One tool call as the chat shows it: a title and a one-line outcome."""
    tool, args, r = entry["tool"], entry.get("arguments") or {}, entry.get("result")
    title = STEP.get(tool, tool)
    ok, detail = True, ""
    if isinstance(r, dict) and r.get("error"):
        ok, detail = False, str(r["error"])[:160]
    elif tool == "search_dvp" and isinstance(r, list) and r:
        detail = f"Best match {r[0]['clause_id']}: {r[0]['title']}"
    elif tool == "search_dvp" and isinstance(r, dict) and r.get("out_of_scope"):
        ok, detail = False, "Out of scope"
    elif tool == "get_clause" and isinstance(r, dict):
        title = f"Reading clause {r.get('id', args.get('clause_id', ''))}"
        detail = r.get("title", "")
        if need := r.get("engineer_inputs_required"):
            detail += f" (needs: {', '.join(n['name'] for n in need)})"
    elif tool == "load_model" and isinstance(r, dict):
        detail = f"{r['nodes']} nodes, {r['elements']} beam elements, {len(r['gauges_mm'])} tube groups"
    elif tool == "apply_load_case" and isinstance(r, dict):
        status = r.get("status")
        ok = status == "staged"
        if ok:
            detail = f"{len(r['loads'])} loads, {len(r['constraints'])} constraints"
            extra = [f"{k} = {v}" for k, v in r.get("engineer_inputs", {}).items()]
            extra += [
                f"{g} tube {v['od']:g} x {v['t']:g} mm" for g, v in r.get("gauge_overrides", {}).items()
            ]
            detail += "; " + ", ".join(extra) if extra else ""
        else:
            detail = f"{status}: " + ", ".join(r.get("missing") or r.get("problems") or [])
    elif tool == "run_checks" and isinstance(r, list):
        n = sum(c["passed"] for c in r)
        ok, detail = n == len(r), f"{n} of {len(r)} checks passed"
    elif tool == "solve" and isinstance(r, dict):
        if r.get("status") == "solved":
            ok = r["overall"] == "PASS"
            detail = (f"{r['overall']}: max von Mises {r['max_von_mises_MPa']} MPa, "
                      f"max displacement {r['max_displacement_mm']} mm")  # fmt: skip
        else:
            ok, detail = False, str(r.get("status"))
    elif tool == "surrogate_estimate" and isinstance(r, dict):
        detail = "; ".join(f"{c['criterion']} about {c['estimate']:g} ({c['band_low']:g} to {c['band_high']:g}) "
                           f"vs limit {c['limit']:g}, trust {c['trust_grade'].split(':')[0]}"
                           for c in r.get("criteria", []))  # fmt: skip
    elif tool == "ask_engineer":
        detail = args.get("question", "")
    return {"tool": tool, "title": title, "detail": detail, "ok": ok, "arguments": args, "result": r}


def summary(conv: Conversation, res) -> dict:
    """Results summary for the chat, built from the tool results (never from the model's prose)."""
    s = conv.session
    out: dict = {
        "stop_reason": res.stop_reason, "seconds": res.seconds, "tool_calls": len(res.tool_calls),
        "steps": [STEP.get(c["tool"], c["tool"]) for c in res.tool_calls],
    }  # fmt: skip
    if not (s.result and s.spec):
        return out
    spec, r = s.spec, s.result
    clause = get_clause(spec.clause_id)
    out["clause"] = {
        "id": clause.id,
        "title": clause.title,
        "component": clause.component,
        "intent": clause.intent,
    }
    base = load_model().gauges
    out["load_case"] = {
        "loads": [
            f"{ld.set}: {ld.magnitude:g} {ld.unit} along {ld.direction}" if ld.kind == "force"
            else f"{ld.set}: {ld.mass:g} {ld.mass_unit} x {ld.accel_g:g} g along {ld.direction}"
            + (f" (x{ld.multiplier:g})" if ld.multiplier != 1 else "")
            for ld in spec.loads
        ],
        "constraints": [f"{c.set}: DOF {''.join(str(d) for d in c.dofs)}" for c in spec.constraints],
        "material": spec.material,
        # only real changes: the model sometimes restates baseline sizes
        "gauges": {g: f"{v.od:g} x {v.t:g} mm" for g, v in spec.gauges.items()
                   if (v.od, v.t) != (base[g].od, base[g].t) if g in base},
    }  # fmt: skip
    out["checks"] = r.get("checks", [])
    if r.get("status") == "solved":
        out["results"] = {
            "overall": r["overall"], "max_von_mises_MPa": r["max_von_mises_MPa"],
            "max_von_mises_group": r["max_von_mises_group"], "max_displacement_mm": r["max_displacement_mm"],
            "verdicts": r["verdicts"], "files": {k: Path(v).name for k, v in r["files"].items()},
            "out_dir": str(Path(r["files"]["bdf"]).parent),
        }  # fmt: skip
    return out


def guide() -> dict:
    """What the app can check and what it cannot, for the page's guide. Read from the clause and model data."""
    model = load_model()
    mats = materials()
    steel = mats[model.card["default_material"]]

    def criterion(a: Acceptance) -> str:
        if a.metric == "max_von_mises":
            return f"max von Mises <= yield / {a.safety_factor:g} ({steel.yield_strength / a.safety_factor:.1f} MPa)"
        if a.metric == "max_displacement":
            return f"max displacement <= {a.limit:g} {a.unit}"
        return f"{a.set} {a.direction} displacement <= {a.limit:g} {a.unit}"

    return {
        "clauses": [
            {"id": c.id, "title": c.title, "component": c.component, "intent": " ".join(c.intent.split()),
             "acceptance": [criterion(a) for a in c.acceptance],
             "inputs": [f"{n.name.replace('_', ' ').capitalize()}, {n.low:g} to {n.high:g} {n.unit}" for n in
                        (RequiredInput.from_load(ld) for ld in c.loads if isinstance(ld, InertiaLoad) and ld.mass is None)]}
            for c in clauses().values()
        ],
        "model": {"nodes": len(model.nodes), "elements": len(model.elements),
                  "groups": {g: f"{v.od:g} x {v.t:g} mm" for g, v in model.gauges.items()}},
        "materials": {name: f"yield {m.yield_strength:g} MPa" for name, m in mats.items()},
        "unsupported": list(UNSUPPORTED),
    }  # fmt: skip


class _Paced:
    """Replay backend: a scripted model turn after a short 'thinking' pause."""

    name = "replay"

    def __init__(self, turns: list[AssistantTurn], on_think):
        self.inner, self.on_think = ScriptedBackend(turns), on_think

    def chat(self, messages, tools):
        self.on_think()
        time.sleep(REPLAY_PAUSE)
        return self.inner.chat(messages, tools)


class _Live:
    def __init__(self, model: str, on_think):
        from .backends.ollama import OllamaBackend

        self.inner, self.on_think = OllamaBackend(model), on_think
        self.name = self.inner.name

    def chat(self, messages, tools):
        self.on_think()
        return self.inner.chat(messages, tools)


class _Fresh:
    """Make the browser check for a newer page on every load; otherwise it can show the old one after an update."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def with_header(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message["headers"], (b"cache-control", b"no-cache")]
            await send(message)

        await self.app(scope, receive, with_header)


class App:
    """One conversation at a time: this is a local, single-user demo."""

    def __init__(self, out_dir: Path = OUT):
        self.out_dir = out_dir
        self.emit = lambda event: None
        self.reset("replay", "passes")
        self.lock = threading.Lock()

    def reset(self, mode: str, demo: str | None = None, model: str = "qwen3:8b") -> None:
        self.mode, self.demo = mode, demo
        think = lambda: self.emit({"type": "thinking"})
        if mode == "replay":
            backend = _Paced(list(DEMOS[demo]["turns"]) if demo else [], think)
        elif mode == "claude":
            backend = claude.ClaudeBackend(CLAUDE_MODEL, think)
        else:
            backend = _Live(model, think)
        self.conv = Conversation(backend, out_dir=self.out_dir)

    def send(self, text: str, emit) -> None:
        """Run one engineer message, calling ``emit`` with each event (thinking, tool, done)."""
        self.emit = emit
        t0 = time.perf_counter()
        last = [t0]

        def on_tool(entry: dict) -> None:
            now = time.perf_counter()
            emit({"type": "tool", **step_view(entry), "ms": round((now - last[0]) * 1000)})
            last[0] = now

        res = self.conv.send(text, on_tool=on_tool)
        reply = self.conv.chat[-1]["content"]
        if res is None:  # an engineer input that failed the range check, answered without the model
            emit(
                {"type": "done", "reply": reply, "summary": {"stop_reason": "input_rejected"}, "field": None}
            )
            return
        s = self.conv.session
        field = (
            field_data(s.spec, s.result["files"]["dat"])
            if s.result and s.result.get("status") == "solved"
            else None
        )
        emit({"type": "done", "reply": reply, "summary": summary(self.conv, res), "field": field,
              "question": res.question, "model": getattr(self.conv.backend, "served_model", None),
              "seconds": round(time.perf_counter() - t0, 1)})  # fmt: skip


def create_app(out_dir: Path = OUT) -> Starlette:
    state = App(out_dir)

    async def index(request: Request):
        return FileResponse(WEB / "index.html")

    def info(request: Request):  # not async: the checks block, so Starlette runs this in a thread
        from .backends.ollama import DEFAULT_MODEL, problem

        check = {"live": lambda: problem(DEFAULT_MODEL), "claude": claude.problem}.get(request.query_params.get("check"))
        return JSONResponse({
            "model": DEFAULT_MODEL, "claude_model": CLAUDE_MODEL, "problem": check() if check else None,
            "demos": {k: {"label": d["label"], "about": d["about"], "messages": d["messages"]} for k, d in DEMOS.items()},
            "guide": guide(),
            "frame": model_data(),
        })  # fmt: skip

    async def new(request: Request):
        body = await request.json()
        state.reset(body.get("mode", "replay"), body.get("demo"), body.get("model", "qwen3:8b"))
        return JSONResponse({"ok": True})

    async def send(request: Request):
        text = (await request.json()).get("text", "").strip()
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def emit(event: dict) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, event)

        def work() -> None:
            with state.lock:
                try:
                    state.send(text, emit)
                except Exception as e:  # noqa: BLE001 - shown in the chat instead of a dead stream
                    emit({"type": "error", "message": f"{type(e).__name__}: {e}"})
            loop.call_soon_threadsafe(queue.put_nowait, None)

        threading.Thread(target=work, daemon=True).start()

        async def stream():
            while (event := await queue.get()) is not None:
                yield json.dumps(event, default=str) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    return Starlette(routes=[
        Route("/", index), Route("/api/info", info), Route("/api/new", new, methods=["POST"]),
        Route("/api/send", send, methods=["POST"]), Mount("/static", StaticFiles(directory=WEB)),
    ], middleware=[Middleware(_Fresh)])  # fmt: skip


def main() -> None:
    import uvicorn

    port = int(os.environ.get("DVP_WEB_PORT", "8600"))
    url = f"http://localhost:{port}"
    print(f"DVP Copilot demo: {url}  (Ctrl+C to stop)")
    if not os.environ.get("DVP_NO_BROWSER"):
        import webbrowser

        threading.Timer(1.5, webbrowser.open, [url]).start()  # after the server is up
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
