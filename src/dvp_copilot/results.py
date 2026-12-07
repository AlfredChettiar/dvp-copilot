"""Read CalculiX ASCII .dat output for U1 beams and recover pipe von Mises stress."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from .deck_builder import orientation
from .frame import FrameModel, section
from .schemas import Acceptance, DvpClause, LoadCaseSpec, Material, Verdict

_HEADER = re.compile(r"^\s*(?:total\s+)?(\w[\w ]*?)\s*\(.*\)\s+for set (\S+)")


def read_dat(path: Path) -> dict[str, dict[str, list[list[float]]]]:
    """{block kind: {set name: rows}}; kinds include 'displacements', 'force', 'stresses'."""
    blocks: dict[str, dict[str, list[list[float]]]] = defaultdict(lambda: defaultdict(list))
    current = None
    for line in Path(path).read_text().splitlines():
        if m := _HEADER.match(line):
            current = blocks[m.group(1).strip()][m.group(2)]
        elif current is not None and line.strip():
            current.append([float(v) for v in line.split()])
    return blocks


def pipe_von_mises(row: list[float], sec: dict[str, float]) -> float:
    """Conservative fibre stress from U1 section forces at one integration point.

    U1 writes (N, M2, M1, V1, V2, T*J) where solids write (sxx..syz), M1/V1 about/along the section
    1-direction; ccx 2.22 scales torque by J (pinned in tests). Peak bending and peak shear are combined as
    if coincident, which is conservative.
    """
    n, m2, m1, v1, v2, tj = row
    sigma = abs(n) / sec["A"] + math.hypot(m1, m2) * sec["ro"] / sec["I"]
    tau = abs(tj / sec["J"]) * sec["ro"] / sec["J"] + 2 * math.hypot(v1, v2) / sec["A"]
    return math.sqrt(sigma**2 + 3 * tau**2)


def element_von_mises(dat, model: FrameModel, spec: LoadCaseSpec) -> dict[int, float]:
    out: dict[int, float] = {}
    for row in dat["stresses"]["EALL"]:
        eid = int(row[0])
        sec = section(model.gauge(model.elements[eid][2], spec.gauges))
        out[eid] = max(out.get(eid, 0.0), pipe_von_mises(row[2:8], sec))
    return out


def displacements(dat) -> dict[int, np.ndarray]:
    return {int(r[0]): np.array(r[1:4]) for r in dat["displacements"]["NALL"]}


def reaction_sum(
    dat, model: FrameModel, bc_nodes: set[int], applied: dict[int, np.ndarray]
) -> tuple[float, float, float]:
    """Total support reaction, rebuilt from ccx's own section forces.

    ccx 2.22's U1 prints wrong RF on 3D frames (axial sign flips at an element's first node, and more), while
    its displacements and section forces are right; tests/test_u1_quirks.py pins both facts. With no
    distributed loads N and V are constant along an element, and the force it puts on its first node is
    N*x - V1*d1 - V2*d2 (d1 the section 1-direction, d2 = x cross d1); the second node gets the opposite.
    Each support node is in equilibrium: R = -(applied load + element forces on the node).
    """
    first_ip = {}
    for r in dat["stresses"]["EALL"]:
        first_ip.setdefault(int(r[0]), r[2:8])
    total = np.zeros(3)
    for n in bc_nodes:
        total -= applied.get(n, np.zeros(3))
    for eid, (n1, n2, _) in model.elements.items():
        if n1 not in bc_nodes and n2 not in bc_nodes:
            continue
        x = model.axis(eid)
        d1 = orientation(x)
        d2 = np.cross(x, d1)
        n_ax, _, _, v1, v2, _ = first_ip[eid]
        on_first = n_ax * x - v1 * d1 - v2 * d2
        total -= on_first * ((n1 in bc_nodes) - (n2 in bc_nodes))
    return tuple(float(v) for v in total)


def criterion_limit(acc: Acceptance, material: Material) -> float:
    return material.yield_strength / acc.safety_factor if acc.safety_factor else acc.limit


def evaluate(clause: DvpClause, run, material: Material) -> list[Verdict]:
    verdicts = []
    for acc in clause.acceptance:
        limit = criterion_limit(acc, material)
        if acc.metric == "max_von_mises":
            value = run.max_von_mises
            label = f"max von Mises <= yield/{acc.safety_factor:g}" if acc.safety_factor else "max von Mises"
        elif acc.metric == "max_displacement":
            value, label = run.max_displacement, "max displacement"
        else:
            value = max(abs(u["xyz".index(acc.direction)]) for u in [run.set_displacements[acc.set]])
            label = f"{acc.set} displacement {acc.direction}"
        verdicts.append(
            Verdict(criterion=label, value=value, limit=limit, unit=acc.unit, passed=value <= limit)
        )
    return verdicts
