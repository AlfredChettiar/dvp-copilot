"""Guardrails: code checks that a staged load case is grounded in what the engineer actually said, before anything
is solved. The LLM proposes a plan (clause, engineer inputs, tube changes, material); this module accepts it only if
every value comes from the clause or from the engineer's own words, and otherwise blocks it with the reasons so the
agent asks instead. M4 showed why: the small model invented a 15 kg luggage mass, ran vague requests on a default
clause, ignored "a thicker down tube", and Claude converted "98 N" to kg itself.

Checks:
1. Clause: named by id, or one of its keywords is in the engineer's words.
2. Engineer inputs: each value must match, within 1%, a mass the engineer wrote (kg, g or lb). No guessing, no
   unit conversion by the model (a force such as "98 N" is never a mass).
3. Conflicts: an acceleration ("2 g") or a mass ("120 kg rider") the engineer wrote that is not in the clause and is
   not an engineer input. Loads come only from the clause, so this must be asked about, not silently ignored.
4. Changes: a tube change or material change the engineer asked for must be in the plan, and every tube size and
   material in the plan must be in the engineer's words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .inputs import _UNITS  # mass units the input parser accepts, with their factor to kg
from .schemas import DvpClause, Gauge, InertiaLoad

TOL = 0.01
G_OR_GRAM = 20.0  # a bare "g" below this is an acceleration, above it grams
NUM = r"(\d+(?:\.\d+)?)"
# every unit the parser accepts, except a bare "t": next to a tube size it means wall thickness
MASS = re.compile(NUM + rf"[\s-]*({'|'.join(u for u in _UNITS if u != 't')})\b", re.IGNORECASE)
ACCEL = re.compile(NUM + r"\s*g\b(?!\w)", re.IGNORECASE)
GROUPS = {"head": r"head tube", "top": r"top tube", "down": r"down ?tubes?", "cradle": r"cradle",
          "seat_rail": r"seat ?rails?", "seat_stay": r"seat ?stays?", "cross": r"cross ?(member|tube)s?"}  # fmt: skip
CHANGE = re.compile(r"\b(thick|thin|bigger|smaller|larger|heavier|lighter|chang|reduc|increas|different|new|other|"
                    r"swap|upgrad|replac)\w*", re.IGNORECASE)  # fmt: skip
MATERIAL_WORDS = re.compile(
    r"\b(material|titanium|alumin\w*|steel|alloy|cr-?mo|chromoly|carbon fib\w*)\b", re.IGNORECASE
)


@dataclass
class Verdict:
    ok: bool
    problems: list[str] = field(default_factory=list)
    plan: dict = field(default_factory=dict)  # every value with where it came from


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOL * max(abs(a), abs(b), 1e-9)


def masses_kg(text: str) -> list[float]:
    out = []
    for value, unit in MASS.findall(text):
        if unit.lower() == "g" and float(value) < G_OR_GRAM:
            continue  # "2 g" is an acceleration
        out.append(float(value) * _UNITS[unit.lower()])
    return out


def accels_g(text: str) -> list[float]:
    return [float(v) for v in ACCEL.findall(text) if float(v) < G_OR_GRAM]  # "5000 g" is a mass in grams


def numbers(text: str) -> list[float]:
    return [float(n) for n in re.findall(NUM, text)]


def _mentions_change(text: str, group_pattern: str) -> bool:
    """A change word or a size in mm next to the tube group ("a thicker down tube", "top tube at 38 x 2.6 mm")."""
    for part in re.split(r"[;!?]|[.,](?!\d)", text):  # not inside "2.6"
        if re.search(group_pattern, part, re.IGNORECASE) and (
            CHANGE.search(part) or re.search(NUM + r"\s*mm", part)
        ):
            return True
    return False


def check(
    clause: DvpClause,
    user_text: str,
    inputs: dict[str, float],
    gauges: dict[str, Gauge],
    material: str | None,
    model_gauges: dict[str, Gauge],
    materials: list[str],
) -> Verdict:
    """inputs are the parsed engineer inputs (kg); gauges and material are the overrides the plan asks for."""
    text = user_text.lower()
    problems: list[str] = []
    plan: dict = {"clause": {"value": clause.id}, "inputs": {}, "gauges": {}, "material": {}}

    # 1. clause grounded in the request
    hits = [k for k in clause.keywords if re.search(r"\b" + re.escape(k.lower()), text)]
    if clause.id.lower() in text:
        plan["clause"]["source"] = f"named: {clause.id}"
    elif hits:
        plan["clause"]["source"] = f"request mentions {hits}"
    else:
        problems.append(
            f"nothing in the request ties it to {clause.id} ({clause.title}); ask which check is meant"
        )

    # 2. engineer inputs come from the engineer's words, as a mass
    stated = masses_kg(text)
    for name, value in inputs.items():
        if any(_close(value, m) for m in stated):
            plan["inputs"][name] = {"value": value, "source": "engineer"}
        else:
            problems.append(
                f"{name} = {value:g} kg is not a mass the engineer gave; ask for it (as a mass, in kg)"
            )

    # 3. stated loads that conflict with the clause
    clause_masses = [ld.mass for ld in clause.loads if isinstance(ld, InertiaLoad) and ld.mass is not None]
    clause_accels = [ld.accel_g for ld in clause.loads if isinstance(ld, InertiaLoad)]
    for a in accels_g(text):
        if not any(_close(a, c) for c in clause_accels):
            problems.append(f"the request says {a:g} g but {clause.id} applies {sorted(set(clause_accels))} g; loads "
                            "come only from the clause, so ask how to proceed")  # fmt: skip
    for m in stated:
        if not any(_close(m, c) for c in clause_masses) and not any(_close(m, v) for v in inputs.values()):
            problems.append(f"the request gives a mass of {m:g} kg that is not in {clause.id} and is not an engineer "
                            "input; loads come only from the clause, so ask how to proceed")  # fmt: skip

    # 4. tube and material changes: asked for <=> in the plan, with the engineer's numbers
    nums = numbers(text)
    for group, pattern in GROUPS.items():
        unchanged = group not in gauges or gauges[group] == model_gauges.get(group)
        if unchanged and _mentions_change(text, pattern):
            problems.append(f"the request asks to change the {group.replace('_', ' ')} tube but gives no size in the "
                            "plan; ask for its OD and wall thickness in mm")  # fmt: skip
    for group, g in gauges.items():
        if g == model_gauges.get(group):
            plan["gauges"][group] = {"value": g.model_dump(), "source": "model card (unchanged)"}
        elif all(any(_close(x, n) for n in nums) for x in (g.od, g.t)):
            plan["gauges"][group] = {"value": g.model_dump(), "source": "engineer"}
        else:
            problems.append(f"{group} tube {g.od:g} x {g.t:g} mm is not a size the engineer gave; ask for it")
    if material == clause.material_ref:
        plan["material"] = {"value": material, "source": "clause (unchanged)"}
    elif material:
        words = re.sub(r"generic_|_steel|_", " ", material).split()
        if material.lower() in text or all(w in text.replace("-", "") for w in words):
            plan["material"] = {"value": material, "source": "engineer"}
        else:
            problems.append(f"material {material} is not what the engineer asked for; ask which material")
    elif MATERIAL_WORDS.search(text):
        problems.append("the request mentions a material but the plan keeps the clause material; known materials are "
                        f"{', '.join(materials)}: use the one asked for, or ask which one")  # fmt: skip
    return Verdict(not problems, problems, plan)
