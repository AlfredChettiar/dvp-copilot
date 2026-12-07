"""Parametric generic double-cradle steel frame from 2-node beams (CalculiX U1).

Axes: x forward, y to the rider's left, z up; mm. The geometry is generic and synthetic.
Run ``python -m dvp_copilot.frame`` to write models/frame_beam/mesh.inp for viewing.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from .schemas import Gauge

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"
ELEMENT_SIZE = 40.0  # mm


def _points() -> dict[str, tuple[float, float, float]]:
    p = {"HT": (620, 0, 820), "HB": (680, 0, 650), "SJ": (60, 0, 760)}
    for s, y in (("L", 1), ("R", -1)):
        p[f"DF{s}"] = (560, 80 * y, 330)  # down tube foot, front engine mount
        p[f"BF{s}"] = (520, 90 * y, 140)  # bottom front corner
        p[f"BR{s}"] = (90, 90 * y, 140)  # bottom rear corner, rear engine mount
        p[f"PV{s}"] = (70, 100 * y, 380)  # swing-arm pivot
        p[f"SU{s}"] = (60, 100 * y, 700)  # seat rail start
        p[f"SS{s}"] = (-260, 100 * y, 740)  # seat stay top
        p[f"TL{s}"] = (-420, 100 * y, 760)  # tail
    return p


def _members() -> list[tuple[str, str, str]]:
    m = [("head", "HT", "HB"), ("top", "HT", "SJ")]
    for s in "LR":
        m += [
            ("top", "SJ", f"SU{s}"),
            ("down", "HB", f"DF{s}"),
            ("cradle", f"DF{s}", f"BF{s}"),
            ("cradle", f"BF{s}", f"BR{s}"),
            ("cradle", f"BR{s}", f"PV{s}"),
            ("cradle", f"PV{s}", f"SU{s}"),
            ("seat_rail", f"SU{s}", f"SS{s}"),
            ("seat_rail", f"SS{s}", f"TL{s}"),
            ("seat_stay", f"PV{s}", f"SS{s}"),
        ]
    m += [("cross", f"{a}L", f"{a}R") for a in ("DF", "BF", "BR", "PV", "SU", "TL")]
    return m


@dataclass
class FrameModel:
    name: str
    nodes: dict[int, np.ndarray]
    elements: dict[int, tuple[int, int, str]]  # id -> (n1, n2, group)
    sets: dict[str, list[int]]
    gauges: dict[str, Gauge]
    card: dict = field(default_factory=dict)

    def gauge(self, group: str, overrides: dict[str, Gauge] | None = None) -> Gauge:
        return (overrides or {}).get(group, self.gauges[group])

    def length(self, eid: int) -> float:
        n1, n2, _ = self.elements[eid]
        return float(np.linalg.norm(self.nodes[n2] - self.nodes[n1]))

    def axis(self, eid: int) -> np.ndarray:
        n1, n2, _ = self.elements[eid]
        d = self.nodes[n2] - self.nodes[n1]
        return d / np.linalg.norm(d)


def section(g: Gauge) -> dict[str, float]:
    ro, ri = g.od / 2, g.od / 2 - g.t
    area = math.pi * (ro**2 - ri**2)
    inertia = math.pi / 4 * (ro**4 - ri**4)
    return {"A": area, "I": inertia, "J": 2 * inertia, "ro": ro}


def generate(gauges: dict[str, Gauge], name: str = "frame_beam") -> FrameModel:
    pts = {k: np.array(v, float) for k, v in _points().items()}
    nodes: dict[int, np.ndarray] = {}
    key_node: dict[str, int] = {}
    for k, xyz in pts.items():
        key_node[k] = len(nodes) + 1
        nodes[key_node[k]] = xyz
    elements: dict[int, tuple[int, int, str]] = {}
    for group, a, b in _members():
        n = max(1, math.ceil(np.linalg.norm(pts[b] - pts[a]) / ELEMENT_SIZE))
        chain = [key_node[a]]
        for i in range(1, n):
            nid = len(nodes) + 1
            nodes[nid] = pts[a] + (pts[b] - pts[a]) * i / n
            chain.append(nid)
        chain.append(key_node[b])
        for n1, n2 in itertools.pairwise(chain):
            elements[len(elements) + 1] = (n1, n2, group)

    rail = {n for n1, n2, g in elements.values() if g == "seat_rail" for n in (n1, n2)}
    rail |= {key_node["TLL"], key_node["TLR"]}
    sets = {
        "HEAD": [key_node["HT"], key_node["HB"]],
        "SWINGARM_PIVOT": [key_node["PVL"], key_node["PVR"]],
        "ENGINE_MOUNTS": [key_node[k] for k in ("DFL", "DFR", "BRL", "BRR")],
        "SEAT": sorted(n for n in rail if -200 <= nodes[n][0] < 0),
        "PILLION": sorted(n for n in rail if -340 <= nodes[n][0] < -200),
        "LUGGAGE": sorted(n for n in rail if nodes[n][0] < -380),
    }
    return FrameModel(name=name, nodes=nodes, elements=elements, sets=sets, gauges=gauges)


def load_model(name: str = "frame_beam") -> FrameModel:
    card_path = MODELS / name / "model_card.yaml"
    card = yaml.safe_load(card_path.read_text())
    gauges = {g: Gauge(**v) for g, v in card["gauges"].items()}
    model = generate(gauges, name)
    model.card = card
    return model


def mesh_inp(model: FrameModel) -> str:
    """Nodes, elements and node sets only; for viewing the bare mesh."""
    from .deck_builder import render_mesh

    return render_mesh(model)


if __name__ == "__main__":
    m = load_model()
    out = MODELS / m.name / "mesh.inp"
    out.write_text(mesh_inp(m))
    print(f"{len(m.nodes)} nodes, {len(m.elements)} elements -> {out}")
