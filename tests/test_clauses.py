"""M1 gate: every clause builds, checks, solves in CalculiX and balances; outputs stay ASCII."""

import time

import pytest

from dvp_copilot.ccx import is_ascii
from dvp_copilot.dvp import spec_from_clause
from dvp_copilot.run_clause import main, run_spec
from dvp_copilot.schemas import Gauge

PARAMS = {"rated_luggage_mass": 10.0}


@pytest.mark.parametrize("clause", [f"DVP-FR-0{i}" for i in range(1, 7)])
def test_clause_solves_and_balances(ccx, tmp_path, clause):
    t0 = time.perf_counter()
    results, run, verdicts = run_spec(spec_from_clause(clause, PARAMS), tmp_path)
    assert time.perf_counter() - t0 < 10
    assert run is not None, [c.message for c in results if not c.passed]
    balance = {c.name: c for c in results}["load_balance"]
    assert balance.passed and balance.value < 0.005
    assert verdicts and all(v.value > 0 for v in verdicts)
    assert is_ascii(run.frd) and is_ascii(run.dat)


def test_head_stiffness_fails_baseline_and_passes_thicker_top_tube(ccx, tmp_path):
    _, _, base = run_spec(spec_from_clause("DVP-FR-05"), tmp_path)
    _, _, thick = run_spec(spec_from_clause("DVP-FR-05", gauges={"top": Gauge(od=38, t=3.2)}), tmp_path)
    assert not base[0].passed and thick[0].passed


def test_unrestrained_model_is_not_solved(tmp_path):
    spec = spec_from_clause("DVP-FR-01")
    spec.constraints = [c for c in spec.constraints if c.set != "HEAD"]
    results, run, _ = run_spec(spec, tmp_path)
    assert run is None and not {c.name: c for c in results}["missing_constraints"].passed


def test_cli_asks_for_missing_input(capsys):
    assert main(["DVP-FR-04"]) == 2
    assert "rated_luggage_mass" in capsys.readouterr().out
