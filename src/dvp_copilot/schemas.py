"""Typed inputs and outputs shared by the tools, the deck builder and the agent."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Axis = Literal["+x", "-x", "+y", "-y", "+z", "-z"]
ForceUnit = Literal["N", "kN", "lbf"]
MassUnit = Literal["kg", "t", "lb"]


class Material(BaseModel):
    name: str
    E: float = Field(description="Young's modulus, MPa")
    nu: float = Field(description="Poisson's ratio")
    density: float = Field(description="t/mm^3")
    yield_strength: float = Field(description="MPa")
    source: str = ""


class Gauge(BaseModel):
    od: float = Field(description="outer diameter, mm")
    t: float = Field(description="wall thickness, mm")


class ForceLoad(BaseModel):
    kind: Literal["force"] = "force"
    set: str
    direction: Axis
    magnitude: float | None = Field(description="total over the set, split equally between its nodes")
    unit: ForceUnit = "N"
    note: str = ""


class InertiaLoad(BaseModel):
    """A lumped mass at a node set under an acceleration in g: F = multiplier * mass * accel_g * 9.81."""

    kind: Literal["inertia"] = "inertia"
    set: str
    direction: Axis
    mass: float | None
    mass_unit: MassUnit = "kg"
    accel_g: float
    multiplier: float = 1.0
    param: str | None = Field(None, description="name of the engineer input that supplies a missing mass")
    param_range: tuple[float, float] | None = Field(
        None, description="plausible range of that input, mass_unit"
    )
    note: str = ""


Load = Annotated[ForceLoad | InertiaLoad, Field(discriminator="kind")]


class Constraint(BaseModel):
    set: str
    dofs: list[int] = Field(description="CalculiX DOFs: 1-3 translations, 4-6 rotations")


class Acceptance(BaseModel):
    metric: Literal["max_von_mises", "max_displacement", "set_displacement"]
    limit: float | None = Field(None, description="absolute limit in `unit`")
    unit: Literal["MPa", "mm"]
    safety_factor: float | None = Field(None, description="limit = material yield / safety_factor")
    set: str | None = None
    direction: Literal["x", "y", "z"] | None = None

    @model_validator(mode="after")
    def _one_limit(self):
        if (self.limit is None) == (self.safety_factor is None):
            raise ValueError("give exactly one of limit or safety_factor")
        return self


class DvpClause(BaseModel):
    id: str
    title: str
    component: str
    intent: str
    setup: str
    loads: list[Load]
    boundary_conditions: list[Constraint]
    material_ref: str
    acceptance: list[Acceptance]
    notes: str = ""
    keywords: list[str] = Field(
        default_factory=list, description="word starts that tie a request to this clause"
    )
    synthetic: Literal[True]

    def text(self) -> str:
        """Plain text used for retrieval."""
        return f"{self.id} {self.title} {self.component} {self.intent} {self.setup} {self.notes}"


class LoadCaseSpec(BaseModel):
    clause_id: str
    model: str = "frame_beam"
    material: str
    gauges: dict[str, Gauge] = Field(default_factory=dict, description="overrides of the model card gauges")
    loads: list[Load]
    constraints: list[Constraint]


class CheckResult(BaseModel):
    name: str
    passed: bool
    value: float | None = None
    limit: float | None = None
    message: str


class RunResult(BaseModel):
    run_id: str
    deck: str
    frd: str
    dat: str
    bdf: str
    hwascii: str
    solve_seconds: float
    max_von_mises: float
    max_von_mises_element: int
    max_von_mises_group: str
    max_displacement: float
    max_displacement_node: int
    reaction_sum: tuple[float, float, float]
    applied_sum: tuple[float, float, float]
    set_displacements: dict[str, tuple[float, float, float]]


class Verdict(BaseModel):
    criterion: str
    value: float
    limit: float
    unit: str
    passed: bool
