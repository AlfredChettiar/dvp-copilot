"""Synthetic DVP clauses and materials, and turning a clause into a LoadCaseSpec."""

from __future__ import annotations

from functools import cache

import yaml

from .frame import ROOT
from .inputs import RequiredInput
from .schemas import DvpClause, Gauge, InertiaLoad, LoadCaseSpec, Material

DATA = ROOT / "data"


class MissingInput(ValueError):
    """A clause needs a value only the engineer can give. The agent must ask, not guess."""

    def __init__(self, clause_id: str, items: list[str]):
        self.clause_id, self.items = clause_id, items
        super().__init__(f"{clause_id} needs: {', '.join(items)}")


@cache
def clauses() -> dict[str, DvpClause]:
    out = {}
    for path in sorted((DATA / "dvp").glob("*.yaml")):
        c = DvpClause(**yaml.safe_load(path.read_text(encoding="utf-8")))
        out[c.id] = c
    return out


@cache
def materials() -> dict[str, Material]:
    raw = yaml.safe_load((DATA / "materials.yaml").read_text(encoding="utf-8"))
    return {name: Material(name=name, **props) for name, props in raw.items()}


def get_clause(clause_id: str) -> DvpClause:
    try:
        return clauses()[clause_id]
    except KeyError:
        raise KeyError(f"unknown clause {clause_id}; known: {', '.join(clauses())}") from None


def spec_from_clause(
    clause_id: str,
    params: dict[str, float | str] | None = None,
    gauges: dict[str, Gauge] | None = None,
    material: str | None = None,
) -> LoadCaseSpec:
    """Copy the clause's loads and BCs into a spec, filling engineer inputs by name. Raises MissingInput."""
    clause = get_clause(clause_id)
    params = params or {}
    loads, missing = [], []
    for load in clause.loads:
        if isinstance(load, InertiaLoad) and load.mass is None:
            if load.param in params:
                mass = RequiredInput.from_load(load).parse(params[load.param])  # InputError if implausible
                load = load.model_copy(update={"mass": mass})
            else:
                missing.append(load.param or f"mass at {load.set}")
        loads.append(load)
    if missing:
        raise MissingInput(clause_id, missing)
    return LoadCaseSpec(
        clause_id=clause_id,
        material=material or clause.material_ref,
        gauges=gauges or {},
        loads=loads,
        constraints=list(clause.boundary_conditions),
    )
