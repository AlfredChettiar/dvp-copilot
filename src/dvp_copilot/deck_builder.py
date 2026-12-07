"""Turn a typed LoadCaseSpec into a CalculiX deck. The only code that writes deck text."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from jinja2 import Environment, PackageLoader, StrictUndefined

from .frame import FrameModel, section
from .schemas import LoadCaseSpec, Material
from .units import load_vector

_env = Environment(loader=PackageLoader("dvp_copilot"), undefined=StrictUndefined, keep_trailing_newline=True)


def orientation(axis: np.ndarray) -> np.ndarray:
    """Section 1-direction exactly perpendicular to the beam axis.

    ccx 2.22's U1 gives wrong results when this vector is oblique to the axis (see tests/test_u1_quirks.py).
    """
    ref = np.array([1.0, 0.0, 0.0]) if abs(axis[2]) > 0.9 else np.array([0.0, 0.0, 1.0])
    v = np.cross(axis, np.cross(ref, axis))
    return v / np.linalg.norm(v)


def elsets(model: FrameModel) -> dict[str, tuple[np.ndarray, list[tuple[int, int, int]]]]:
    """One element set per (group, orientation): every straight member gets its own exact section axes."""
    keys: dict[tuple[str, tuple[float, ...]], str] = {}
    out: dict[str, tuple[np.ndarray, list[tuple[int, int, int]]]] = {}
    for eid, (n1, n2, group) in model.elements.items():
        v = orientation(model.axis(eid))
        key = (group, tuple(np.round(v, 6)))
        if key not in keys:
            keys[key] = f"{group.upper()}_{sum(k[0] == group for k in keys) + 1}"
            out[keys[key]] = (v, [])
        out[keys[key]][1].append((eid, n1, n2))
    return out


def render_mesh(model: FrameModel) -> str:
    return _env.get_template("mesh.inp.j2").render(
        nodes=sorted(model.nodes.items()),
        elsets=[(name, elems) for name, (_, elems) in sorted(elsets(model).items())],
        nsets=sorted(model.sets.items()),
    )


def nodal_forces(model: FrameModel, spec: LoadCaseSpec) -> dict[int, np.ndarray]:
    """Each load's total split equally over its set's nodes."""
    forces: dict[int, np.ndarray] = defaultdict(lambda: np.zeros(3))
    for load in spec.loads:
        ids = model.sets[load.set]
        for nid in ids:
            forces[nid] = forces[nid] + load_vector(load) / len(ids)
    return dict(forces)


def build_deck(model: FrameModel, spec: LoadCaseSpec, material: Material) -> str:
    sections = []
    for name, (v, _) in sorted(elsets(model).items()):
        group = name.rsplit("_", 1)[0].lower()
        g = model.gauge(group, spec.gauges)
        orient = ", ".join(f"{c:.8f}" for c in v)
        sections.append({"group": group, "elset": name, "od": g.od, "t": g.t, "orient": orient, **section(g)})
    cloads = [
        (nid, dof + 1, f[dof])
        for nid, f in sorted(nodal_forces(model, spec).items())
        for dof in range(3)
        if abs(f[dof]) > 0
    ]
    bcs = [(c.set, dof) for c in spec.constraints for dof in c.dofs]
    return _env.get_template("deck.inp.j2").render(
        spec=spec,
        material=material,
        mesh=render_mesh(model),
        sections=sections,
        bcs=bcs,
        cloads=cloads,
    )
