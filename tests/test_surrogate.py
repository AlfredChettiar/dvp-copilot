"""Surrogate screening: estimates with calibrated bands from the committed samples; never a verdict."""

import pytest

from dvp_copilot import surrogate
from dvp_copilot.frame import load_model
from dvp_copilot.schemas import Gauge
from dvp_copilot.tools import Session

CARD = load_model().gauges


def test_estimate_at_the_model_card_matches_the_solver():
    # FR-05 on the baseline frame solves to 9.134 mm head displacement (M3 check); the surrogate must agree
    e = surrogate.estimate("DVP-FR-05")
    (c,) = e["criteria"]
    assert c["band_low"] <= 9.134 <= c["band_high"] and abs(c["estimate"] - 9.134) < 0.1
    assert c["trust_grade"].startswith("A") and "below" not in c["trust_grade"]  # 9.13 is clearly above 8.5


def test_every_criterion_fits_well():
    for crits in surrogate.loo_r2().values():
        assert min(crits.values()) > 0.99


def test_outside_the_trained_range_says_so():
    thick = {"down": Gauge(od=CARD["down"].od, t=CARD["down"].t * 2)}
    assert surrogate.estimate("DVP-FR-02", thick)["criteria"][0]["trust_grade"].startswith("C")
    new_od = {"down": Gauge(od=40, t=CARD["down"].t)}
    assert "OD changed" in surrogate.estimate("DVP-FR-02", new_od)["criteria"][0]["trust_grade"]


def test_a_missing_engineer_input_is_not_guessed():
    with pytest.raises(ValueError, match="rated_luggage_mass"):
        surrogate.estimate("DVP-FR-04")


def test_the_tool_never_gives_a_verdict(tmp_path):
    s = Session(out_dir=tmp_path)
    out = s.call("surrogate_estimate", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 10}})
    assert "not a verdict" in out["source"] and "overall" not in out
    assert s.result is None and s.spec is None  # nothing staged or solved
