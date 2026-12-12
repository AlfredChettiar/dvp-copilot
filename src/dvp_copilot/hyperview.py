"""HyperView output: a Nastran bulk model (.bdf) plus Altair ASCII results (.hwascii) for every solve.

HyperView does not read CalculiX .frd. It reads a Nastran model and, as results, Altair's HWASCII format
(help.altair.com, HyperWorks Desktop reference, "Generic ASCII Reader"). Node and element ids match the
CalculiX deck. Element results use $ID_POOL = Beam, the pool HyperView gives Nastran CBAR elements; without
it they land in a separate "Elements" pool and do not contour (checked with hvtrans + h3dToXml in tests).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from .deck_builder import nodal_forces, orientation
from .frame import FrameModel, section
from .results import pipe_von_mises
from .schemas import LoadCaseSpec, Material


def write_bdf(model: FrameModel, spec: LoadCaseSpec, material: Material, path: Path) -> Path:
    """Complete linear static Nastran/OptiStruct deck: one SUBCASE with SPC1 constraints and FORCE loads,
    GRID / CBAR / PBARL TUBE / MAT1, one property per tube group (named for HyperMesh). Same ids, loads and
    BCs as the CalculiX deck, so HyperMesh shows the full load case."""
    groups = sorted({g for _, _, g in model.elements.values()})
    pid = {g: i + 1 for i, g in enumerate(groups)}
    lines = [
        f"$ DVP Copilot model for {spec.clause_id}; units N, mm, t, s, MPa. Results: matching .hwascii",
        "SOL 101",
        "CEND",
        f"TITLE = DVP Copilot {spec.clause_id}",
        "SUBCASE 1",
        f"  LABEL = {spec.clause_id}",
        "  SPC = 1",
        "  LOAD = 1",
        "  DISPLACEMENT = ALL",
        "  STRESS = ALL",
        "  SPCFORCE = ALL",
        "BEGIN BULK",
    ]
    lines += [f"GRID,{n},,{x:.4f},{y:.4f},{z:.4f}" for n, (x, y, z) in sorted(model.nodes.items())]
    lines.append(f"MAT1,1,{material.E:g},,{material.nu:g},{material.density:g}")
    for g in groups:
        gauge = model.gauge(g, spec.gauges)
        lines += [
            f'$HMNAME PROP{pid[g]:>20d}"{g}"',  # HyperMesh's fixed-width form; OptiStruct warns on others
            f"PBARL,{pid[g]},1,,TUBE",
            f",{gauge.od / 2:g},{gauge.od / 2 - gauge.t:g}",
        ]
    for eid, (n1, n2, g) in sorted(model.elements.items()):
        v = orientation(model.axis(eid))
        lines.append(f"CBAR,{eid},{pid[g]},{n1},{n2},{v[0]:.6f},{v[1]:.6f},{v[2]:.6f}")
    for c in spec.constraints:
        dofs = "".join(str(d) for d in sorted(c.dofs))
        lines.append(f"$ constraint set {c.set}, DOFs {dofs}")
        lines += [f"SPC1,1,{dofs},{n}" for n in model.sets[c.set]]
    lines.append("$ loads: each clause load split equally over its set's nodes (same as the CalculiX deck)")
    for n, f in sorted(nodal_forces(model, spec).items()):
        mag = float(np.linalg.norm(f))
        if mag > 0:
            lines.append(f"FORCE,1,{n},0,{mag:.6g},{f[0] / mag:.8f},{f[1] / mag:.8f},{f[2] / mag:.8f}")
    lines.append("ENDDATA")
    path.write_text("\n".join(lines) + "\n")
    return path


def _block(binding: str, result: str, rows: list[tuple[int, list[float]]], subcase: str) -> list[str]:
    head = [f'$SUBCASE = 1 "{subcase}"', f"$BINDING = {binding}"]
    if binding == "ELEMENT":
        head.append("$ID_POOL = Beam")
    head += ["$COLUMN_INFO = ENTITY_ID", f"$RESULT_TYPE = {result}"]
    return head + [f"{i:<10d}" + "  ".join(f"{v:.6E}" for v in vals) for i, vals in rows] + [""]


def write_hwascii(dat, model: FrameModel, spec: LoadCaseSpec, title: str, path: Path) -> Path:
    """Nodal displacement and rotation vectors; per-element max von Mises, axial force, moment and torque."""
    subcase = f"{spec.clause_id} {title}"
    disp = [(int(r[0]), r[1:7]) for r in dat["displacements"]["NALL"]]
    worst: dict[int, list[float]] = {}  # eid -> [von Mises, |N|, |M|, |T|], max over integration points
    for r in dat["stresses"]["EALL"]:
        eid = int(r[0])
        sec = section(model.gauge(model.elements[eid][2], spec.gauges))
        n, m2, m1, _, _, tj = r[2:8]
        vals = [pipe_von_mises(r[2:8], sec), abs(n), math.hypot(m1, m2), abs(tj / sec["J"])]
        worst[eid] = [max(a, b) for a, b in zip(worst.get(eid, vals), vals, strict=True)]
    lines = ["ALTAIR ASCII FILE", f"$TITLE = DVP Copilot {spec.clause_id} (CalculiX, units N mm MPa)"]
    lines += _block("NODE", "Displacement(v)", [(n, d[:3]) for n, d in disp], subcase)
    lines += _block("NODE", "Rotation(v)", [(n, d[3:6]) for n, d in disp], subcase)
    for k, name in enumerate(["von Mises Stress", "Axial Force", "Bending Moment", "Torque"]):
        lines += _block("ELEMENT", f"{name}(s)", [(e, [w[k]]) for e, w in sorted(worst.items())], subcase)
    path.write_text("\n".join(lines))
    return path
