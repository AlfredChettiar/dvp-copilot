"""Hand-check case through the full pipeline: 500 mm steel tube, OD 20 x 2, fixed root, 100 N tip load in -y.

    python -m dvp_copilot.cantilever

Writes <out>/cantilever/CANTILEVER.{inp,frd,dat,bdf,hwascii}; <out> defaults to runs/. Expected: tip deflection PL^3/3EI = 4.279 mm,
root moment 50,000 Nmm, root von Mises M*r/I = 107.8 MPa.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from .frame import FrameModel, section
from .run_clause import RUNS, solve
from .schemas import Constraint, ForceLoad, Gauge, LoadCaseSpec

P, L, E = 100.0, 500.0, 210000.0
GAUGE = Gauge(od=20.0, t=2.0)


def model() -> FrameModel:
    nodes = {i + 1: np.array([L * i / 10, 0.0, 0.0]) for i in range(11)}
    elements = {i + 1: (i + 1, i + 2, "tube") for i in range(10)}
    return FrameModel("cantilever", nodes, elements, {"ROOT": [1], "TIP": [11]}, {"tube": GAUGE})


def spec() -> LoadCaseSpec:
    return LoadCaseSpec(
        clause_id="CANTILEVER",
        material="generic_tube_steel",
        loads=[ForceLoad(set="TIP", direction="-y", magnitude=P, unit="N")],
        constraints=[Constraint(set="ROOT", dofs=[1, 2, 3, 4, 5, 6])],
    )


def expected() -> dict[str, float]:
    s = section(GAUGE)
    return {"tip_deflection": P * L**3 / (3 * E * s["I"]), "root_von_mises": P * L * s["ro"] / s["I"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=RUNS, help="folder for run outputs (default: runs/)")
    run = solve(model(), spec(), ap.parse_args().out, title="Cantilever hand check", run_id="cantilever")
    exp = expected()
    print(f"tip deflection {run.max_displacement:.4f} mm  (PL^3/3EI = {exp['tip_deflection']:.4f} mm)")
    print(f"max von Mises  {run.max_von_mises:.1f} MPa (M r / I  = {exp['root_von_mises']:.1f} MPa)")
    for key in ("deck", "frd", "dat", "bdf", "hwascii"):
        print(f"  {key:8s} {getattr(run, key)}")
    assert math.isclose(run.max_displacement, exp["tip_deflection"], rel_tol=0.01)
