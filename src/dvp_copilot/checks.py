"""The five deterministic checks a durability engineer runs by hand before trusting a result."""

from __future__ import annotations

import numpy as np

from .frame import FrameModel, section
from .schemas import CheckResult, ForceLoad, LoadCaseSpec, Material
from .units import RANGES, load_newtons, mass_kg

STEEL_DENSITY = 7.85e-9  # t/mm^3, the density the model card's expected masses assume
BALANCE_TOL = 0.005


def _out_of_range(name: str, value: float) -> str | None:
    lo, hi, unit = RANGES[name]
    if not lo <= value <= hi:
        return f"{name}={value:g} {unit} is outside the plausible range {lo:g} to {hi:g} {unit}"
    return None


def check_units(spec: LoadCaseSpec, material: Material) -> CheckResult:
    problems = [
        p for k in ("E", "nu", "density", "yield_strength") if (p := _out_of_range(k, getattr(material, k)))
    ]
    for load in spec.loads:
        if isinstance(load, ForceLoad):
            if load.magnitude is None:
                problems.append(f"force at {load.set} has no magnitude")
            elif p := _out_of_range("force", load_newtons(load)):
                problems.append(f"{load.set}: {p}")
        else:
            if load.mass is None:
                problems.append(f"mass at {load.set} is missing")
                continue
            for key, value in (("accel_g", load.accel_g), ("mass", mass_kg(load))):
                if p := _out_of_range(key, value):
                    problems.append(f"{load.set}: {p}")
    return CheckResult(
        name="units",
        passed=not problems,
        message="; ".join(problems) or "all loads and properties carry units in plausible ranges",
    )


def rigid_body_rank(model: FrameModel, spec: LoadCaseSpec) -> int:
    """Rank of the constrained DOFs against the 6 rigid-body modes; 6 means fully restrained."""
    centre = np.mean(list(model.nodes.values()), axis=0)
    rows = []
    for c in spec.constraints:
        for nid in model.sets.get(c.set, []):
            r = (model.nodes[nid] - centre) / 1000.0  # metres, for conditioning
            for dof in c.dofs:
                e = np.eye(3)[(dof - 1) % 3]
                rows.append(np.r_[e, np.cross(r, e)] if dof <= 3 else np.r_[np.zeros(3), e])
    return int(np.linalg.matrix_rank(np.array(rows), tol=1e-6)) if rows else 0


def check_constraints(model: FrameModel, spec: LoadCaseSpec) -> CheckResult:
    rank = rigid_body_rank(model, spec)
    ok = rank == 6
    msg = (
        "all 6 rigid-body DOFs are restrained"
        if ok
        else f"only {rank} of 6 rigid-body DOFs are restrained; the model would move as a mechanism. "
        "Add constraints from the clause before solving."
    )
    return CheckResult(name="missing_constraints", passed=ok, value=rank, limit=6, message=msg)


def check_free_nodes(model: FrameModel, spec: LoadCaseSpec) -> CheckResult:
    attached = {n for n1, n2, _ in model.elements.values() for n in (n1, n2)}
    problems = []
    if free := sorted(set(model.nodes) - attached):
        problems.append(f"{len(free)} node(s) not attached to any element: {free[:10]}")
    used = {ld.set for ld in spec.loads} | {c.set for c in spec.constraints}
    for name in sorted(used):
        if name not in model.sets:
            problems.append(f"set {name} does not exist (known: {', '.join(sorted(model.sets))})")
        elif loose := [n for n in model.sets[name] if n not in attached]:
            problems.append(f"set {name} references unattached node(s) {loose}")
    return CheckResult(
        name="free_nodes",
        passed=not problems,
        value=len(problems),
        limit=0,
        message="; ".join(problems) or "no free nodes; every load and BC set exists and is attached",
    )


def model_mass_kg(model: FrameModel, spec: LoadCaseSpec, material: Material) -> float:
    vol = sum(
        model.length(e) * section(model.gauge(g, spec.gauges))["A"] for e, (_, _, g) in model.elements.items()
    )
    return vol * material.density * 1000.0


def expected_mass_kg(model: FrameModel, spec: LoadCaseSpec) -> float:
    """Model card masses, scaled by wall area for overridden gauges."""
    total = 0.0
    for group, kg in model.card["expected_mass_kg"].items():
        base, new = section(model.gauges[group])["A"], section(model.gauge(group, spec.gauges))["A"]
        total += kg * new / base
    return total


def check_mass(model: FrameModel, spec: LoadCaseSpec, material: Material) -> CheckResult:
    mass, expected = model_mass_kg(model, spec, material), expected_mass_kg(model, spec)
    tol = model.card.get("mass_tolerance", 0.02)
    err = abs(mass - expected) / expected
    return CheckResult(
        name="mass",
        passed=err <= tol,
        value=round(mass, 3),
        limit=round(expected, 3),
        message=f"model mass {mass:.3f} kg vs expected {expected:.3f} kg ({err:.1%}, tolerance {tol:.0%})"
        + ("" if err <= tol else ". Check density units (t/mm^3) and the material."),
    )


def pre_solve_checks(model: FrameModel, spec: LoadCaseSpec, material: Material) -> list[CheckResult]:
    return [
        check_units(spec, material),
        check_constraints(model, spec),
        check_free_nodes(model, spec),
        check_mass(model, spec, material),
    ]


def check_load_balance(applied: tuple[float, ...], reactions: tuple[float, ...]) -> CheckResult:
    """Reactions must cancel applied loads in every direction, within 0.5% of the applied load magnitude."""
    a, r = np.array(applied), np.array(reactions)
    scale = float(np.linalg.norm(a))
    if scale == 0:
        return CheckResult(name="load_balance", passed=False, message="no load applied")
    err = float(np.max(np.abs(a + r)) / scale)
    return CheckResult(
        name="load_balance",
        passed=err <= BALANCE_TOL,
        value=err,
        limit=BALANCE_TOL,
        message=f"max imbalance {err:.3%} of applied load (applied {np.round(a, 1).tolist()} N, "
        f"reactions {np.round(r, 1).tolist()} N)",
    )
