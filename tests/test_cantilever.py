"""M0 gate: CalculiX solves a hand-written cantilever and matches beam theory."""

import math
import re
import shutil
from pathlib import Path

from dvp_copilot.ccx import is_ascii, run_ccx

FIXTURE = Path(__file__).parent / "fixtures" / "cantilever.inp"


def _first_block(dat_text: str, header: str) -> list[float]:
    block = dat_text.split(header, 1)[1]
    line = next(ln for ln in block.splitlines() if re.match(r"\s+\d+\s", ln))
    return [float(v) for v in line.split()[1:]]


def test_tip_deflection_matches_beam_theory(ccx, tmp_path):
    inp = tmp_path / "cantilever.inp"
    shutil.copy(FIXTURE, inp)
    run = run_ccx(inp)
    dat = run.dat.read_text()

    E, P, L, ro, ri = 210000.0, 100.0, 500.0, 10.0, 8.0
    inertia = math.pi / 4 * (ro**4 - ri**4)
    expected = P * L**3 / (3 * E * inertia)
    uy = _first_block(dat, "displacements")[1]
    assert abs(-uy - expected) / expected < 0.01

    reaction_y = _first_block(dat, "forces")[1]
    assert abs(reaction_y - P) / P < 0.005


def test_solver_output_is_ascii(ccx, tmp_path):
    inp = tmp_path / "cantilever.inp"
    shutil.copy(FIXTURE, inp)
    run = run_ccx(inp)
    assert run.frd.read_bytes().startswith(b"    1C")
    assert is_ascii(run.frd) and is_ascii(run.dat)


def test_deck_has_no_solver_warnings(ccx, tmp_path):
    """Generated decks use current cards only (ccx once warned that *BEAM GENERAL SECTION is obsolete)."""
    from dvp_copilot.dvp import spec_from_clause
    from dvp_copilot.run_clause import run_spec

    _, run, _ = run_spec(spec_from_clause("DVP-FR-01"), tmp_path)
    assert "WARNING" not in Path(run.deck).with_suffix(".log").read_text()
