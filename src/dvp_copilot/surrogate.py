"""Surrogate screening: a Gaussian-process estimate of each clause's acceptance values over the tube wall thicknesses,
fitted on the pipeline's own CalculiX solves. The agent may use it to screen "what if" options; only solve() gives a
verdict. Same split as the frame-optimisation work: the surrogate explores, the solver decides.

Features: the wall thickness of each tube group (outer diameters fixed at the model card) and, for clauses with an
engineer input, that input. Training samples: `dvp-copilot surrogate-sample` (data/surrogate/samples.json).
"""

from __future__ import annotations

import json
import warnings
from functools import cache
from pathlib import Path

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel

from .dvp import clauses, get_clause, spec_from_clause
from .frame import load_model
from .run_clause import run_spec
from .schemas import Gauge, InertiaLoad

DATA = Path(__file__).resolve().parents[2] / "data" / "surrogate" / "samples.json"
CALIB = DATA.with_name("calibration.json")  # separate solves, used only to set the band width
T_RANGE = (0.7, 1.4)  # wall thickness sampled from 0.7x to 1.4x the model card
GROUPS = sorted(load_model().gauges)
Z_MIN = 2.0  # band = estimate +- z * standard deviation, z calibrated per criterion (at least 2)


def inputs_of(clause_id: str) -> dict[str, tuple[float, float]]:
    """Engineer inputs of a clause with their valid range (kg)."""
    return {ld.param: ld.param_range for ld in get_clause(clause_id).loads
            if isinstance(ld, InertiaLoad) and ld.mass is None}  # fmt: skip


def bounds(clause_id: str) -> tuple[list[str], np.ndarray, np.ndarray]:
    card = load_model().gauges
    names = [f"t_{g}" for g in GROUPS] + list(inputs_of(clause_id))
    lo = [card[g].t * T_RANGE[0] for g in GROUPS] + [r[0] for r in inputs_of(clause_id).values()]
    hi = [card[g].t * T_RANGE[1] for g in GROUPS] + [r[1] for r in inputs_of(clause_id).values()]
    return names, np.array(lo), np.array(hi)


def sample(n: int = 60, seed: int = 0, out_dir: Path | None = None, path: Path = DATA) -> dict:
    """Latin-hypercube samples per clause, each solved in CalculiX. Writes and returns {clause: [rows]}."""
    rng = np.random.default_rng(seed)
    card = load_model().gauges
    data: dict[str, list[dict]] = {}
    for cid in sorted(clauses()):
        names, lo, hi = bounds(cid)
        u = (rng.permuted(np.tile(np.arange(n), (len(names), 1)), axis=1).T + rng.random((n, len(names)))) / n
        rows = []
        for x in lo + u * (hi - lo):
            ts, ins = x[: len(GROUPS)], dict(zip(names[len(GROUPS) :], x[len(GROUPS) :], strict=True))
            gauges = {g: Gauge(od=card[g].od, t=round(float(t), 3)) for g, t in zip(GROUPS, ts, strict=True)}
            spec = spec_from_clause(cid, {k: round(float(v), 3) for k, v in ins.items()}, gauges)
            _, run, verdicts = run_spec(spec, out_dir or path.parent / "runs")
            if run is None:
                continue
            rows.append({"x": [round(float(v), 3) for v in x],
                         "y": {v.criterion: v.value for v in verdicts}, "limit": {v.criterion: v.limit for v in verdicts}})  # fmt: skip
        data[cid] = rows
        print(f"{cid}: {len(rows)} samples")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"names": {c: bounds(c)[0] for c in data}, "samples": data}, indent=1),
                    encoding="utf-8")  # fmt: skip
    _models.cache_clear()
    return data


def _gp() -> GaussianProcessRegressor:
    kernel = ConstantKernel(1.0) * RBF(np.ones(1), (1e-2, 1e3)) + WhiteKernel(1e-4, (1e-8, 1e-1))
    return GaussianProcessRegressor(kernel, normalize_y=True, n_restarts_optimizer=2, random_state=0)


def _loo(gp: GaussianProcessRegressor, X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Leave-one-out predictions, with the fitted kernel held fixed."""
    keep = ~np.eye(len(y), dtype=bool)
    return np.array([GaussianProcessRegressor(gp.kernel_, normalize_y=True, optimizer=None)
                     .fit(X[k], y[k]).predict(X[i : i + 1])[0] for i, k in enumerate(keep)])  # fmt: skip


@cache
def _models(path: Path = DATA) -> dict[str, dict[str, tuple[GaussianProcessRegressor, float, float, float]]]:
    """{clause: {criterion: (gp, limit, z, loo_r2)}}, fitted on the unit cube. z widens the band so that 95% of the
    errors on separate calibration solves fall inside it: the raw 2-sigma bands held only 67 to 87% of fresh solves,
    and leave-one-out errors did not show it."""
    calib = (
        json.loads(CALIB.read_text(encoding="utf-8"))["samples"] if path == DATA and CALIB.exists() else {}
    )
    raw = json.loads(path.read_text(encoding="utf-8"))["samples"]
    out = {}
    for cid, rows in raw.items():
        _, lo, hi = bounds(cid)
        X = (np.array([r["x"] for r in rows]) - lo) / (hi - lo)
        out[cid] = {}
        for crit in rows[0]["y"]:
            gp = _gp()
            gp.kernel.k1.k2.length_scale = np.ones(X.shape[1])  # one length scale per feature
            with warnings.catch_warnings():  # a feature with no effect drives its length scale to the bound
                warnings.simplefilter("ignore", ConvergenceWarning)
                y = np.array([r["y"][crit] for r in rows])
                gp.fit(X, y)
            mu = _loo(gp, X, y)
            r2 = 1 - float(np.sum((y - mu) ** 2) / np.sum((y - y.mean()) ** 2))
            z = Z_MIN
            if calib.get(cid):
                Xc = (np.array([r["x"] for r in calib[cid]]) - lo) / (hi - lo)
                mc, sc = gp.predict(Xc, return_std=True)
                yc = np.array([r["y"][crit] for r in calib[cid]])
                z = max(Z_MIN, float(np.quantile(np.abs(yc - mc) / sc, 0.95)))
            out[cid][crit] = (gp, rows[0]["limit"][crit], z, round(r2, 4))
    return out


def estimate(clause_id: str, gauges: dict[str, Gauge] | None = None, inputs: dict[str, float] | None = None,
             path: Path = DATA) -> dict:  # fmt: skip
    """Estimate each acceptance value with a band, and grade how far to trust it. Never a verdict."""
    card, gauges, inputs = load_model().gauges, gauges or {}, inputs or {}
    names, lo, hi = bounds(clause_id)
    missing = [n for n in inputs_of(clause_id) if n not in inputs]
    if missing:
        raise ValueError(f"{clause_id} needs engineer inputs {missing}; ask the engineer, do not guess")
    od_changed = [g for g, v in gauges.items() if v.od != card[g].od]
    x = np.array(
        [gauges.get(g, card[g]).t for g in GROUPS] + [float(inputs[n]) for n in inputs_of(clause_id)]
    )
    outside = [n for n, v, a, b in zip(names, x, lo, hi, strict=True) if not a - 1e-9 <= v <= b + 1e-9]
    out = {"clause": clause_id, "source": "surrogate (Gaussian process on CalculiX solves); not a verdict",
           "criteria": []}  # fmt: skip
    for crit, (gp, limit, z, _) in _models(path)[clause_id].items():
        mu, sd = gp.predict(((x - lo) / (hi - lo))[None, :], return_std=True)
        est, lo_b, hi_b = float(mu[0]), float(mu[0] - z * sd[0]), float(mu[0] + z * sd[0])
        if od_changed or outside:
            grade = "C: outside the trained range" + (f" (OD changed: {od_changed})" if od_changed else
                                                      f" ({outside})") + "; solve to know"  # fmt: skip
        elif lo_b <= limit <= hi_b:
            grade = "B: the band includes the limit; solve to decide"
        else:
            grade = f"A: the band is clearly {'below' if hi_b < limit else 'above'} the limit; still confirm with solve"
        out["criteria"].append({"criterion": crit, "estimate": round(est, 3), "band_low": round(lo_b, 3),
                                "band_high": round(hi_b, 3), "limit": limit, "trust_grade": grade})  # fmt: skip
    return out


def loo_r2(path: Path = DATA) -> dict[str, dict[str, float]]:
    """Leave-one-out R2 per clause and criterion, with the fitted hyperparameters held fixed."""
    return {cid: {crit: m[3] for crit, m in crits.items()} for cid, crits in _models(path).items()}
