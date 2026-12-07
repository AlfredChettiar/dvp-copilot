"""Each deterministic check: one passing and one failing fixture."""

import numpy as np
import pytest

from dvp_copilot import checks
from dvp_copilot.dvp import materials, spec_from_clause
from dvp_copilot.frame import load_model
from dvp_copilot.schemas import Constraint, ForceLoad


@pytest.fixture
def model():
    return load_model()


@pytest.fixture
def spec():
    return spec_from_clause("DVP-FR-01")


@pytest.fixture
def steel():
    return materials()["generic_tube_steel"]


def test_units(spec, steel):
    assert checks.check_units(spec, steel).passed
    gpa_slip = steel.model_copy(update={"E": 210.0})  # E typed in GPa
    r = checks.check_units(spec, gpa_slip)
    assert not r.passed and "E=210" in r.message
    huge_g = spec.model_copy(update={"loads": [spec.loads[0].model_copy(update={"accel_g": 3000.0})]})
    assert not checks.check_units(huge_g, steel).passed


def test_missing_constraints(model, spec):
    r = checks.check_constraints(model, spec)
    assert r.passed and r.value == 6
    no_head = spec.model_copy(update={"constraints": [c for c in spec.constraints if c.set != "HEAD"]})
    r = checks.check_constraints(model, no_head)
    assert not r.passed and r.value == 5  # free to rotate about the pivot axis
    assert checks.check_constraints(model, spec.model_copy(update={"constraints": []})).value == 0


def test_free_nodes(model, spec):
    assert checks.check_free_nodes(model, spec).passed
    model.nodes[9999] = np.array([0.0, 0.0, 0.0])
    model.sets["ORPHAN"] = [9999]
    bad = spec.model_copy(
        update={"loads": [ForceLoad(set="ORPHAN", direction="-z", magnitude=100, unit="N")]}
    )
    r = checks.check_free_nodes(model, bad)
    assert not r.passed and "9999" in r.message
    typo = spec.model_copy(update={"constraints": [Constraint(set="PIVOT", dofs=[1, 2, 3])]})
    assert "does not exist" in checks.check_free_nodes(load_model(), typo).message


def test_mass(model, spec, steel):
    assert checks.check_mass(model, spec, steel).passed
    aluminium_by_mistake = steel.model_copy(update={"density": 2.7e-9})
    r = checks.check_mass(model, spec, aluminium_by_mistake)
    assert not r.passed and r.value < r.limit


def test_load_balance():
    assert checks.check_load_balance((0, 0, -1000.0), (0.1, 0, 999.0)).passed
    r = checks.check_load_balance((0, 0, -1000.0), (0, 0, 900.0))  # a load the solver never saw
    assert not r.passed and r.value == pytest.approx(0.1)
    assert not checks.check_load_balance((0, 0, 0), (0, 0, 0)).passed
