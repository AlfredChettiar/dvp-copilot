"""Frame result plot: beams as 3D lines coloured by von Mises, on the deformed shape over the undeformed one."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed: the app and the tests only render to images
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Line3DCollection

from .frame import load_model
from .results import displacements, element_von_mises, read_dat
from .schemas import LoadCaseSpec


def frame_figure(spec: LoadCaseSpec, dat: str | Path, scale: float | None = None) -> tuple[Figure, float]:
    """The figure and the displacement scale used. ``scale=None`` makes the largest displacement 8% of the frame."""
    model = load_model(spec.model)
    data = read_dat(Path(dat))
    vm = element_von_mises(data, model, spec)
    disp = displacements(data)
    xyz = np.array(list(model.nodes.values()))
    size = float(np.ptp(xyz, axis=0).max())
    d_max = max(float(np.linalg.norm(u)) for u in disp.values())
    if scale is None:
        scale = 0.08 * size / d_max if d_max > 0 else 1.0
    deformed = {n: p + scale * disp.get(n, np.zeros(3)) for n, p in model.nodes.items()}

    eids = sorted(model.elements)
    before = [[model.nodes[model.elements[e][0]], model.nodes[model.elements[e][1]]] for e in eids]
    after = [[deformed[model.elements[e][0]], deformed[model.elements[e][1]]] for e in eids]
    stress = np.array([vm[e] for e in eids])

    fig = plt.figure(figsize=(7, 5.5), dpi=110)
    ax = fig.add_subplot(projection="3d")
    ax.add_collection(Line3DCollection(before, colors="0.75", linewidths=0.8, linestyles="dashed"))
    lines = Line3DCollection(after, cmap="turbo", linewidths=2.4)
    lines.set_array(stress)
    ax.add_collection(lines)
    e_max = eids[int(stress.argmax())]
    mid = (deformed[model.elements[e_max][0]] + deformed[model.elements[e_max][1]]) / 2
    ax.scatter(*mid, color="black", s=30, depthshade=False)
    ax.text(*mid, f"  max {stress.max():.0f} MPa", fontsize=8)

    pts = np.vstack([xyz, np.array(list(deformed.values()))])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    ax.set(
        xlim=(lo[0], hi[0]),
        ylim=(lo[1], hi[1]),
        zlim=(lo[2], hi[2]),
        xlabel="x, mm",
        ylabel="y, mm",
        zlabel="z, mm",
    )
    ax.set_box_aspect(np.maximum(hi - lo, 1e-6))
    ax.view_init(elev=18, azim=-60)
    fig.colorbar(lines, ax=ax, shrink=0.6, pad=0.1, label="von Mises, MPa")
    ax.set_title(f"{spec.clause_id}: deformed x{scale:.0f} (dashed: undeformed)\n"
                 f"max {stress.max():.1f} MPa, max displacement {d_max:.3f} mm", fontsize=9)  # fmt: skip
    fig.tight_layout()
    return fig, scale


def field_data(spec: LoadCaseSpec, dat: str | Path) -> dict:
    """The solved frame as JSON for the web viewer: geometry, tube sizes, per-element von Mises, nodal displacements,
    and the load and constraint node sets. Same numbers as the verdict (read from the same .dat)."""
    model = load_model(spec.model)
    data = read_dat(Path(dat))
    vm = element_von_mises(data, model, spec)
    disp = displacements(data)
    eids = sorted(model.elements)
    nids = sorted(model.nodes)
    index = {n: i for i, n in enumerate(nids)}

    def gauge(g: str) -> list[float]:
        gg = model.gauge(g, spec.gauges)
        return [gg.od, gg.t]

    return {
        "clause_id": spec.clause_id,
        "nodes": [[round(float(v), 3) for v in model.nodes[n]] for n in nids],
        "node_ids": nids,
        "disp": [[float(v) for v in disp.get(n, np.zeros(3))] for n in nids],
        "elements": [[index[model.elements[e][0]], index[model.elements[e][1]]] for e in eids],
        "element_ids": eids,
        "groups": [model.elements[e][2] for e in eids],
        "gauges": {g: gauge(g) for g in sorted({model.elements[e][2] for e in eids})},
        "von_mises": [float(vm[e]) for e in eids],
        "constraints": [
            {"set": c.set, "dofs": c.dofs, "nodes": [index[n] for n in model.sets[c.set]]}
            for c in spec.constraints
        ],
        "loads": [
            {"set": ld.set, "direction": ld.direction, "nodes": [index[n] for n in model.sets[ld.set]]}
            for ld in spec.loads
        ],
    }


def model_data(name: str = "frame_beam") -> dict:
    """The undeformed frame for the viewer before any solve."""
    model = load_model(name)
    nids = sorted(model.nodes)
    index = {n: i for i, n in enumerate(nids)}
    eids = sorted(model.elements)
    return {
        "nodes": [[round(float(v), 3) for v in model.nodes[n]] for n in nids],
        "elements": [[index[model.elements[e][0]], index[model.elements[e][1]]] for e in eids],
        "element_ids": eids,
        "groups": [model.elements[e][2] for e in eids],
        "gauges": {g: [v.od, v.t] for g, v in model.gauges.items()},
    }
