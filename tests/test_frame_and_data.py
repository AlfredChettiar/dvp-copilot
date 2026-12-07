import pytest

from dvp_copilot.checks import expected_mass_kg, model_mass_kg
from dvp_copilot.dvp import MissingInput, clauses, materials, spec_from_clause
from dvp_copilot.frame import load_model


def test_frame_has_sets_and_no_free_nodes():
    m = load_model()
    attached = {n for a, b, _ in m.elements.values() for n in (a, b)}
    assert attached == set(m.nodes)
    for name in ("HEAD", "SWINGARM_PIVOT", "ENGINE_MOUNTS", "SEAT", "PILLION", "LUGGAGE"):
        assert m.sets[name], name
    assert 150 <= len(m.elements) <= 500


def test_model_card_mass_matches_generator():
    m = load_model()
    spec = spec_from_clause("DVP-FR-01")
    assert model_mass_kg(m, spec, materials()["generic_tube_steel"]) == pytest.approx(
        expected_mass_kg(m, spec), 0.001
    )


def test_six_synthetic_clauses_load():
    cs = clauses()
    assert sorted(cs) == [f"DVP-FR-0{i}" for i in range(1, 7)]
    assert all(c.synthetic for c in cs.values())
    assert all(c.material_ref in materials() for c in cs.values())


def test_ambiguous_clause_asks_instead_of_guessing():
    with pytest.raises(MissingInput) as e:
        spec_from_clause("DVP-FR-04")
    assert e.value.items == ["rated_luggage_mass"]
    spec = spec_from_clause("DVP-FR-04", {"rated_luggage_mass": 10})
    assert spec.loads[1].mass == 10
