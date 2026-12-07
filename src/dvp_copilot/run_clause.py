"""Build, check, solve and evaluate one DVP clause, no LLM involved.

python -m dvp_copilot.run_clause DVP-FR-01
python -m dvp_copilot.run_clause DVP-FR-04 --param rated_luggage_mass=10 --gauge seat_rail=22.2x2.0
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from . import checks
from .ccx import run_ccx
from .deck_builder import build_deck, nodal_forces
from .dvp import MissingInput, get_clause, materials, spec_from_clause
from .frame import ROOT, FrameModel, load_model
from .hyperview import write_bdf, write_hwascii
from .results import displacements, element_von_mises, evaluate, reaction_sum, read_dat
from .schemas import CheckResult, Gauge, LoadCaseSpec, RunResult, Verdict

RUNS = ROOT / "runs"


def solve(
    model: FrameModel,
    spec: LoadCaseSpec,
    out_dir: Path = RUNS,
    title: str | None = None,
    run_id: str | None = None,
) -> RunResult:
    """Deck, CalculiX solve, then results; every solve also writes the HyperView .bdf + .hwascii pair."""
    material = materials()[spec.material]
    run_id = (
        run_id or f"{spec.clause_id}_{time.strftime('%Y%m%d-%H%M%S')}_{time.perf_counter_ns() % 10**6:06d}"
    )
    run_dir = Path(out_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    inp = run_dir / f"{spec.clause_id}.inp"
    inp.write_text(build_deck(model, spec, material))
    ccx = run_ccx(inp)
    dat = read_dat(ccx.dat)
    bdf = write_bdf(model, spec, material, inp.with_suffix(".bdf"))
    hwascii = write_hwascii(
        dat, model, spec, title or get_clause(spec.clause_id).title, inp.with_suffix(".hwascii")
    )
    vm = element_von_mises(dat, model, spec)
    disp = displacements(dat)
    e_max = max(vm, key=vm.get)
    n_max = max(disp, key=lambda n: np.linalg.norm(disp[n]))
    # Set displacement: the node with the largest magnitude in the set, as a vector.
    set_disp = {
        name: tuple(max((disp[n] for n in ids), key=np.linalg.norm).tolist())
        for name, ids in model.sets.items()
    }
    forces = nodal_forces(model, spec)
    applied = sum(forces.values(), np.zeros(3))
    bc_nodes = {n for c in spec.constraints for n in model.sets[c.set]}
    return RunResult(
        run_id=run_id,
        deck=str(inp),
        frd=str(ccx.frd),
        dat=str(ccx.dat),
        bdf=str(bdf),
        hwascii=str(hwascii),
        solve_seconds=ccx.seconds,
        max_von_mises=vm[e_max],
        max_von_mises_element=e_max,
        max_von_mises_group=model.elements[e_max][2],
        max_displacement=float(np.linalg.norm(disp[n_max])),
        max_displacement_node=n_max,
        reaction_sum=reaction_sum(dat, model, bc_nodes, forces),
        applied_sum=tuple(applied.tolist()),
        set_displacements=set_disp,
    )


def run_spec(
    spec: LoadCaseSpec, out_dir: Path = RUNS
) -> tuple[list[CheckResult], RunResult | None, list[Verdict]]:
    """Pre-solve checks gate the solve; load balance runs after it."""
    model = load_model(spec.model)
    material = materials()[spec.material]
    results = checks.pre_solve_checks(model, spec, material)
    if not all(c.passed for c in results):
        return results, None, []
    run = solve(model, spec, out_dir)
    results.append(checks.check_load_balance(run.applied_sum, run.reaction_sum))
    return results, run, evaluate(get_clause(spec.clause_id), run, material)


def _kv(items: list[str]) -> dict[str, str]:
    return dict(i.split("=", 1) for i in items)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clause")
    ap.add_argument("--param", action="append", default=[], help="engineer input, name=value")
    ap.add_argument("--gauge", action="append", default=[], help="group=ODxT in mm, e.g. down=32x2.6")
    ap.add_argument("--material")
    ap.add_argument("--out", type=Path, default=RUNS, help="folder for run outputs (default: runs/)")
    args = ap.parse_args(argv)
    gauges = {
        g: Gauge(od=float(v.split("x")[0]), t=float(v.split("x")[1])) for g, v in _kv(args.gauge).items()
    }
    params = {k: float(v) for k, v in _kv(args.param).items()}
    try:
        spec = spec_from_clause(args.clause, params, gauges, args.material)
    except MissingInput as e:
        print(f"ASK ENGINEER: {e}  (pass --param name=value)")
        return 2
    t0 = time.perf_counter()
    results, run, verdicts = run_spec(spec, args.out)
    print(f"\n{spec.clause_id}: {get_clause(spec.clause_id).title}")
    for c in results:
        print(f"  [{'ok' if c.passed else 'FAIL'}] {c.name:20s} {c.message}")
    if run is None:
        print("Pre-solve checks failed; not solved.")
        return 1
    print(
        f"  max von Mises {run.max_von_mises:.1f} MPa (element {run.max_von_mises_element}, "
        f"{run.max_von_mises_group}); max displacement {run.max_displacement:.3f} mm"
    )
    print(f"\n  {'criterion':38s} {'value':>9s} {'limit':>9s}  result")
    for v in verdicts:
        print(
            f"  {v.criterion:38s} {v.value:9.2f} {v.limit:9.2f}  {'PASS' if v.passed else 'FAIL'} ({v.unit})"
        )
    ok = all(c.passed for c in results) and all(v.passed for v in verdicts)
    print(f"\n  OVERALL: {'PASS' if ok else 'FAIL'}   deck {run.deck}")
    print(f"  HyperView: model {run.bdf}")
    print(f"             results {run.hwascii}   ({time.perf_counter() - t0:.1f} s total)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
