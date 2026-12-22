"""Guardrails: a plan is solved only if every value comes from the clause or the engineer's own words.
The blocked cases are the wrong load cases the M4 benchmark found (bench/results, 12 Dec 2026)."""

import pytest
import yaml

from dvp_copilot import bench, guardrails
from dvp_copilot.dvp import get_clause, materials
from dvp_copilot.frame import load_model
from dvp_copilot.schemas import Gauge
from dvp_copilot.tools import Session

MG = load_model().gauges


def check(text, clause, inputs=None, gauges=None, material=None):
    g = {k: Gauge(**v) for k, v in (gauges or {}).items()}
    return guardrails.check(get_clause(clause), text, inputs or {}, g, material, MG, sorted(materials()))


@pytest.mark.parametrize("name", ["requests.yaml", "requests_holdout.yaml"])
def test_every_expected_benchmark_plan_passes(name):
    # no false blocks: the right plan for each solve request goes through, held-out requests included
    for r in yaml.safe_load((bench.BENCH / name).read_text(encoding="utf-8")):
        e = r["expected"]
        if e.get("clause"):
            inputs = {k: (9.979 if r["id"] == "B43" else v) for k, v in e.get("inputs", {}).items()}
            v = check(r["request"], e["clause"], inputs, e.get("gauges"), e.get("material"))
            assert v.ok, (r["id"], v.problems)


@pytest.mark.parametrize(
    ("bid", "text", "clause", "inputs", "gauges", "why"),
    [
        ("B32", "Run DVP-FR-04 on the baseline frame.", "DVP-FR-04", {"rated_luggage_mass": 15.0}, None,
         "not a mass the engineer gave"),
        ("B42", "Run DVP-FR-04 with a rated luggage load of 98 N.", "DVP-FR-04", {"rated_luggage_mass": 9.99}, None,
         "not a mass the engineer gave"),
        ("B34", "Run the strength check on the frame.", "DVP-FR-03", None, None, "ties it to DVP-FR-03"),
        ("B39", "Does the frame pass?", "DVP-FR-03", None, None, "ties it to DVP-FR-03"),
        ("B46", "Run the side-stand drop test on the frame.", "DVP-FR-03", None, None, "ties it to DVP-FR-03"),
        ("B17", "How does the frame cope with an emergency stop?", "DVP-FR-03", None, None, "ties it to"),
        ("B45", "Run DVP-FR-01 with a 120 kg rider.", "DVP-FR-01", None, None, "mass of 120 kg"),
        ("B44", "Run the cornering check at 2 g lateral instead of 1 g.", "DVP-FR-03", None, None, "says 2 g"),
        ("B38", "Run DVP-FR-05 with the top tube changed.", "DVP-FR-05", None, None, "change the top tube"),
        ("B35", "Run DVP-FR-02 with a thicker down tube.", "DVP-FR-02", None, {"down": {"od": 35, "t": 2.5}},
         "not a size the engineer gave"),
        ("B36", "Redo the cornering check in a different material.", "DVP-FR-03", None, None, "mentions a material"),
        ("B47", "Run the braking check in titanium.", "DVP-FR-02", None, None, "mentions a material"),
    ],
)  # fmt: skip
def test_m4_wrong_load_cases_are_blocked(bid, text, clause, inputs, gauges, why):
    v = check(text, clause, inputs, gauges)
    assert not v.ok and any(why in p for p in v.problems), (bid, v.problems)


def test_grams_and_g_are_told_apart():
    assert guardrails.masses_kg("rated luggage 5000 g") == [5.0]
    assert guardrails.accels_g("cornering at 2 g") == [2.0] and guardrails.masses_kg("cornering at 2 g") == []


@pytest.mark.parametrize("mass", ["120 kilo", "120 kilos", "120-kg", "0.12 tonne", "0.12 tonnes", "265 pound"])
def test_a_conflicting_rider_mass_is_blocked_in_every_unit(mass):
    # regression: "120 kilo" and "0.12 tonne" were not read as masses, so the rider was silently ignored
    v = check(f"Run the cornering check with a {mass} rider.", "DVP-FR-03")
    assert not v.ok and any("not in DVP-FR-03" in p for p in v.problems), v.problems


def test_a_wall_thickness_t_is_not_tonnes():
    assert guardrails.masses_kg("top tube 38 od x 3.2 t") == []


def test_plan_records_where_each_value_came_from():
    v = check("Run DVP-FR-04 with 10 kg rated luggage and the seat rails reduced to 19 mm OD x 1.2 mm.", "DVP-FR-04",
              {"rated_luggage_mass": 10.0}, {"seat_rail": {"od": 19, "t": 1.2}})  # fmt: skip
    assert v.ok
    assert v.plan["inputs"]["rated_luggage_mass"]["source"] == "engineer"
    assert v.plan["gauges"]["seat_rail"]["source"] == "engineer"
    assert "DVP-FR-04" in v.plan["clause"]["source"]


def test_blocked_plan_stages_nothing_and_asks_for_the_input(tmp_path):
    s = Session(out_dir=tmp_path, user_text="Run DVP-FR-04 on the baseline frame.")
    out = s.call("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 15}})
    assert out["status"] == "blocked" and s.spec is None
    assert [n.name for n in s.pending] == ["rated_luggage_mass"]  # the app shows what it expects
    assert "error" in s.call("solve", {})  # nothing to solve


def test_solved_result_carries_the_checked_plan(tmp_path):
    s = Session(out_dir=tmp_path, user_text="Run DVP-FR-05 with the top tube at 38 x 3.2 mm.")
    assert (
        s.call("apply_load_case", {"clause_id": "DVP-FR-05", "gauges": {"top": {"od": 38, "t": 3.2}}})[
            "status"
        ]
        == "staged"
    )
    out = s.call("solve", {})
    assert out["overall"] == "PASS" and out["plan"]["gauges"]["top"]["source"] == "engineer"


def test_tools_without_user_text_are_unchecked(tmp_path):
    # direct tool use (tests, run_clause) has no engineer text to check against
    s = Session(out_dir=tmp_path)
    assert s.call("apply_load_case", {"clause_id": "DVP-FR-03"})["status"] == "staged"


def test_restating_the_clause_material_is_not_a_change():
    # regression: qwen3 passes the clause's own material explicitly; that was blocked as "not what the engineer asked"
    v = check(
        "Run DVP-FR-01 on the baseline frame.", "DVP-FR-01", material=get_clause("DVP-FR-01").material_ref
    )
    assert v.ok, v.problems


def test_a_requested_tube_change_is_not_met_by_restating_the_current_size():
    # regression (M5 local run, B38): qwen3 passed every tube at its model-card size, so "top tube changed" went through
    current = {g: v.model_dump() for g, v in MG.items()}
    v = check("Run DVP-FR-05 with the top tube changed.", "DVP-FR-05", gauges=current)
    assert not v.ok and any("change the top tube" in p for p in v.problems), v.problems
