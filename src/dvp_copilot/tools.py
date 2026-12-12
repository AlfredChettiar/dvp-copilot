"""The agent's tools: typed, tested functions over the M1 pipeline. The LLM picks tools and arguments; it never
writes deck text, loads or constraints. Loads and BCs always come from the clause; the agent can only name the
clause, supply engineer inputs the clause asks for, and override tube gauges or the material."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from rank_bm25 import BM25Okapi

from . import checks, guardrails
from .ccx import CcxError
from .dvp import MissingInput, clauses, get_clause, materials, spec_from_clause
from .frame import load_model
from .inputs import RequiredInput
from .run_clause import RUNS, run_spec
from .schemas import Gauge, InertiaLoad, LoadCaseSpec
from .scope import refusal, unsupported


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class SearchDvpArgs(BaseModel):
    query: str = Field(description="what the engineer wants checked, in plain words")


class GetClauseArgs(BaseModel):
    clause_id: str = Field(description="clause id such as DVP-FR-03")


class LoadModelArgs(BaseModel):
    name: str = Field("frame_beam", description="model name; only frame_beam exists")


class ApplyLoadCaseArgs(BaseModel):
    clause_id: str = Field(description="the governing clause; its loads and constraints are used as written")
    inputs: dict[str, float | str] = Field(
        default_factory=dict,
        description="values the clause says the engineer must supply, by input name, in the unit get_clause gives, "
        "e.g. {'rated_luggage_mass': 10}",
    )
    gauges: dict[str, Gauge] = Field(
        default_factory=dict,
        description="tube changes the engineer asked for, by group (head, top, down, cradle, seat_rail, seat_stay, "
        "cross), e.g. {'down': {'od': 32, 't': 2.6}}; mm",
    )
    material: str | None = Field(None, description="material name if the engineer asked for a different one")


class SurrogateArgs(BaseModel):
    clause_id: str = Field(description="the clause to screen against")
    gauges: dict[str, Gauge] = Field(default_factory=dict, description="candidate tube sizes by group; mm. Only the "
                                     "wall thickness is in the trained range; a changed OD is out of range")  # fmt: skip
    inputs: dict[str, float] = Field(default_factory=dict, description="engineer inputs the clause needs, as for "
                                     "apply_load_case")  # fmt: skip


class NoArgs(BaseModel):
    pass


class AskEngineerArgs(BaseModel):
    question: str = Field(description="one clear question naming exactly what is missing or ambiguous")


@dataclass
class Session:
    """Tool state for one request."""

    retrieval: bool = True
    out_dir: Path = RUNS / "agent"
    spec: LoadCaseSpec | None = None
    result: dict[str, Any] | None = None
    solved_spec: LoadCaseSpec | None = None  # the spec behind result (the agent may stage again afterwards)
    question: str | None = None
    pending: list[RequiredInput] = field(default_factory=list)  # inputs the engineer still has to give
    log: list[dict] = field(default_factory=list)
    user_text: str | None = None  # everything the engineer said; when set, plans are checked against it
    plan: dict | None = None  # the checked plan behind spec: every value with its source

    # --- tools -------------------------------------------------------------------------------------------------
    def search_dvp(self, a: SearchDvpArgs) -> list[dict] | dict:
        if kind := unsupported(a.query):
            return {"out_of_scope": kind, "message": refusal(kind)}
        cs = list(clauses().values())
        bm25 = BM25Okapi([_tokens(c.text()) for c in cs])
        scores = bm25.get_scores(_tokens(a.query))
        ranked = sorted(zip(scores, cs, strict=True), key=lambda t: -t[0])[:3]
        return [{"clause_id": c.id, "title": c.title, "intent": c.intent.strip(), "score": round(float(s), 2)}
                for s, c in ranked]  # fmt: skip

    def list_dvp(self, a: NoArgs) -> list[dict]:
        return [{"clause_id": c.id, "title": c.title} for c in clauses().values()]

    def get_clause(self, a: GetClauseArgs) -> dict:
        c = get_clause(a.clause_id)
        needs = [
            RequiredInput.from_load(ld) for ld in c.loads if isinstance(ld, InertiaLoad) and ld.mass is None
        ]
        self.pending = needs
        return {
            **c.model_dump(exclude={"synthetic"}),
            "engineer_inputs_required": [n.as_dict() for n in needs],
        }

    def load_model(self, a: LoadModelArgs) -> dict:
        m = load_model(a.name)
        return {
            "name": m.name,
            "nodes": len(m.nodes),
            "elements": len(m.elements),
            "sets": {k: m.card["sets"][k] for k in m.sets},
            "gauges_mm": {g: v.model_dump() for g, v in m.gauges.items()},
            "default_material": m.card["default_material"],
            "materials": sorted(materials()),
        }

    def apply_load_case(self, a: ApplyLoadCaseArgs) -> dict:
        model = load_model()
        if unknown := sorted(set(a.gauges) - set(model.gauges)):
            raise ValueError(f"unknown tube group(s) {unknown}; groups are {sorted(model.gauges)}")
        if a.material and a.material not in materials():
            raise ValueError(f"unknown material {a.material}; known: {sorted(materials())}")
        try:
            self.spec = spec_from_clause(a.clause_id, a.inputs, a.gauges, a.material)
        except MissingInput as e:
            self.spec = None
            self.pending = [n for n in self._needs(a.clause_id) if n.name in e.items]
            return {"status": "missing_input", "missing": e.items,
                    "instruction": "Do not guess. Call ask_engineer for these values."}  # fmt: skip
        if self.user_text is not None:
            inputs = {ld.param: ld.mass for ld in self.spec.loads if isinstance(ld, InertiaLoad) and ld.param}
            v = guardrails.check(get_clause(a.clause_id), self.user_text, inputs, a.gauges, a.material,
                                 model.gauges, sorted(materials()))  # fmt: skip
            if not v.ok:
                self.spec, self.plan = None, None
                bad = {n for n in inputs if any(p.startswith(n) for p in v.problems)}
                self.pending = [n for n in self._needs(a.clause_id) if n.name in bad]
                return {"status": "blocked", "problems": v.problems,
                        "instruction": "Nothing was staged. Do not solve and do not guess: call ask_engineer with one "
                                       "question that resolves these problems."}  # fmt: skip
            self.plan = v.plan
        self.pending = []
        return {"status": "staged", "plan": self.plan, "clause_id": a.clause_id, "loads": [ld.model_dump() for ld in self.spec.loads],
                "constraints": [c.model_dump() for c in self.spec.constraints],
                "engineer_inputs": {ld.param: f"{ld.mass:g} {ld.mass_unit}" for ld in self.spec.loads
                                    if isinstance(ld, InertiaLoad) and ld.param},
                "gauge_overrides": {g: v.model_dump() for g, v in a.gauges.items()},
                "material": self.spec.material}  # fmt: skip

    def run_checks(self, a: NoArgs) -> list[dict]:
        spec = self._staged()
        return [
            c.model_dump() for c in checks.pre_solve_checks(load_model(), spec, materials()[spec.material])
        ]

    def solve(self, a: NoArgs) -> dict:
        spec = self._staged()
        results, run, verdicts = run_spec(spec, self.out_dir)
        self.solved_spec = spec
        out: dict[str, Any] = {"checks": [c.model_dump() for c in results]}
        if run is None:
            out["status"] = "not_solved: a pre-solve check failed"
        else:
            out |= {
                "status": "solved",
                "max_von_mises_MPa": round(run.max_von_mises, 1),
                "max_von_mises_group": run.max_von_mises_group,
                "max_displacement_mm": round(run.max_displacement, 3),
                "verdicts": [v.model_dump() for v in verdicts],
                "overall": "PASS"
                if all(c.passed for c in results) and all(v.passed for v in verdicts)
                else "FAIL",
                "files": {"deck": run.deck, "dat": run.dat, "bdf": run.bdf, "hwascii": run.hwascii},
            }
        if self.plan is not None:
            out["plan"] = self.plan  # what was solved, with where each value came from
        self.result = out
        return out

    def surrogate_estimate(self, a: SurrogateArgs) -> dict:
        from . import surrogate  # scikit-learn loads only when the agent screens

        return surrogate.estimate(a.clause_id, a.gauges, a.inputs)

    def ask_engineer(self, a: AskEngineerArgs) -> dict:
        self.question = a.question
        return {"status": "question sent to the engineer; stop and wait"}

    def _needs(self, clause_id: str) -> list[RequiredInput]:
        return [RequiredInput.from_load(ld) for ld in get_clause(clause_id).loads
                if isinstance(ld, InertiaLoad) and ld.mass is None]  # fmt: skip

    def _staged(self) -> LoadCaseSpec:
        if self.spec is None:
            raise ValueError("no load case staged; call apply_load_case first")
        return self.spec

    # --- registry ----------------------------------------------------------------------------------------------
    def tools(self) -> dict[str, tuple[type[BaseModel], str]]:
        t = {
            "search_dvp": (SearchDvpArgs, "Find the DVP clauses that match a request (BM25 over clause text)."),
            "get_clause": (GetClauseArgs, "Read one DVP clause: loads, constraints, acceptance, required inputs."),
            "load_model": (LoadModelArgs, "Describe the frame model: sets, tube groups and gauges, materials."),
            "apply_load_case": (ApplyLoadCaseArgs, ("Stage the clause's load case, with engineer inputs, tube "
                                "gauge changes or a material change the engineer asked for.")),
            "run_checks": (NoArgs, "Run the deterministic pre-solve checks on the staged load case."),
            "solve": (NoArgs, "Run the checks, solve in CalculiX and evaluate PASS/FAIL against the clause."),
            "surrogate_estimate": (SurrogateArgs, ("Quick estimate of a clause's acceptance values for candidate tube "
                                   "wall thicknesses, with an uncertainty band and a trust grade. For 'what if' "
                                   "screening only: never a verdict; confirm the chosen design with solve.")),
            "ask_engineer": (AskEngineerArgs, "Ask the engineer for missing or ambiguous information. Ends the turn."),
        }  # fmt: skip
        if not self.retrieval:
            del t["search_dvp"]
            t["list_dvp"] = (NoArgs, "List the DVP clause ids and titles.")
        return t

    def schemas(self) -> list[dict]:
        """Ollama/OpenAI-style function schemas generated from the Pydantic argument models."""
        return [
            {
                "type": "function",
                "function": {"name": n, "description": d, "parameters": m.model_json_schema()},
            }
            for n, (m, d) in self.tools().items()
        ]

    def call(self, name: str, raw_args: dict) -> Any:
        """Validate arguments, run the tool, return a JSON-able result. Errors come back as {'error': ...}."""
        if name not in self.tools():
            return {"error": f"unknown tool {name}; tools are {sorted(self.tools())}"}
        model, _ = self.tools()[name]
        args = model.model_validate(raw_args or {})  # ValidationError is handled by the agent loop
        try:
            return getattr(self, name)(args)
        except CcxError as e:  # solver missing or failed: nothing the model can fix, so the agent stops
            return {"error": f"solver error: {e}", "fatal": True}
        except (KeyError, ValueError) as e:  # includes InputError: the model can correct or ask the engineer
            return {"error": str(e).strip("'\"")}
