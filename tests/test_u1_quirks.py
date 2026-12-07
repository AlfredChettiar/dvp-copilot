"""Pin the ccx 2.22 U1 beam behaviour the pipeline relies on, so a solver upgrade that changes it fails loudly.

- Displacements and section forces are correct (closed-form checks below).
- Printed RF is wrong (axial sign at an element's first node), so reactions are rebuilt from section forces.
- Torque is printed multiplied by J.
"""

import math
import re
from pathlib import Path

import numpy as np
import pytest

from dvp_copilot.ccx import run_ccx
from dvp_copilot.deck_builder import build_deck, nodal_forces
from dvp_copilot.dvp import materials
from dvp_copilot.frame import FrameModel, section
from dvp_copilot.results import reaction_sum, read_dat
from dvp_copilot.schemas import Constraint, ForceLoad, Gauge, LoadCaseSpec

FIXTURE = Path(__file__).parent / "fixtures" / "cantilever.inp"
E, A = 210000.0, section(Gauge(od=20, t=2))["A"]


def _fixed_fixed(axis) -> FrameModel:
    """500 mm beam along an oblique axis, 10 elements, both ends fixed, loaded at 150 mm."""
    e = np.asarray(axis, float) / np.linalg.norm(axis)
    nodes = {i + 1: e * 50.0 * i for i in range(11)}
    elements = {i + 1: (i + 1, i + 2, "tube") for i in range(10)}
    sets = {"A": [1], "B": [11], "P": [4]}
    return FrameModel("ff", nodes, elements, sets, {"tube": Gauge(od=20, t=2)})


@pytest.mark.parametrize("axis", [(1, 0, 0), (1, 0.5, 0.8), (0, 0.2, 1)])
def test_reactions_from_section_forces(ccx, tmp_path, axis):
    model = _fixed_fixed(axis)
    spec = LoadCaseSpec(
        clause_id="FF",
        material="generic_tube_steel",
        loads=[
            ForceLoad(set="P", direction="+x", magnitude=1000, unit="N"),
            ForceLoad(set="P", direction="-z", magnitude=300, unit="N"),
        ],
        constraints=[
            Constraint(set="A", dofs=[1, 2, 3, 4, 5, 6]),
            Constraint(set="B", dofs=[1, 2, 3, 4, 5, 6]),
        ],
    )
    inp = tmp_path / "ff.inp"
    inp.write_text(build_deck(model, spec, materials()["generic_tube_steel"]))
    dat = read_dat(run_ccx(inp).dat)
    forces = nodal_forces(model, spec)
    applied = sum(forces.values(), np.zeros(3))
    reactions = np.array(reaction_sum(dat, model, {1, 11}, forces))
    assert np.allclose(reactions, -applied, atol=0.01 * np.linalg.norm(applied))

    # Axial displacement at the load point: P_axial * a * b / (L * E * A), a = 150, b = 350.
    e = model.axis(1)
    p_axial = applied @ e
    u4 = np.array(next(r[1:4] for r in dat["displacements"]["NALL"] if int(r[0]) == 4))
    assert u4 @ e == pytest.approx(p_axial * 150 * 350 / (500 * E * A), rel=0.01)


def test_printed_rf_is_still_wrong(ccx, tmp_path):
    """If this starts failing, ccx fixed U1 reactions; reaction_sum could go back to reading RF."""
    inp = tmp_path / "c.inp"
    deck = FIXTURE.read_text().replace("TIP,2,-100", "TIP,1,1000").replace("*NODE PRINT,NSET=ROOT\nRF", "")
    inp.write_text(deck.replace("*END STEP", "*NODE PRINT,NSET=ROOT\nRF\n*END STEP"))
    dat = read_dat(run_ccx(inp).dat)
    assert dat["forces"]["ROOT"][0][1] == pytest.approx(+1000, rel=1e-3)  # true reaction is -1000


def test_torque_printed_times_j(ccx, tmp_path):
    inp = tmp_path / "t.inp"
    inp.write_text(
        FIXTURE.read_text()
        .replace("TIP,2,-100", "TIP,4,2000")
        .replace("*EL FILE", "*EL PRINT,ELSET=EB\nS\n*EL FILE")
    )
    run = run_ccx(inp)
    dat = read_dat(run.dat)
    j = 2 * math.pi / 4 * (10**4 - 8**4)
    assert dat["stresses"]["EB"][0][7] == pytest.approx(2000 * j, rel=1e-3)
    twist = [float(v) for v in re.findall(r"^\s+11\s+(.*)$", run.dat.read_text(), re.MULTILINE)[0].split()][3]
    assert twist == pytest.approx(2000 * 500 / (E / 2.6 * j), rel=1e-3)
