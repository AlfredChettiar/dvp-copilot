"""Engineer inputs: parsing, range checks, the ask loop, and a missing solver (alfred's M2 crash, 7 Dec 2026)."""

from pathlib import Path

import pytest

from dvp_copilot import ccx as ccx_mod
from dvp_copilot.agent import run_agent
from dvp_copilot.backends import AssistantTurn, ToolCall
from dvp_copilot.backends.scripted import ScriptedBackend
from dvp_copilot.cli import collect_inputs
from dvp_copilot.dvp import get_clause
from dvp_copilot.inputs import InputError, RequiredInput
from dvp_copilot.tools import GetClauseArgs, Session

LUGGAGE = RequiredInput.from_load(get_clause("DVP-FR-04").loads[1])


@pytest.mark.parametrize(
    ("answer", "kg"),
    [("5", 5), ("5 kg", 5), ("5kg", 5), ("rated luggage mass is 5 kg", 5), ("The rated luggage mass is 5.5 KG.", 5.5),
     ("5000 g", 5), ("11 lb", 11 * 0.45359237), (7, 7), ("5 for now", 5),
     ("5 kilos", 5), ("11-lb", 11 * 0.45359237), ("0.005 tonnes", 5)],
)  # fmt: skip
def test_answers_in_any_plain_form_parse_to_kg(answer, kg):
    assert LUGGAGE.parse(answer) == pytest.approx(kg)


@pytest.mark.parametrize(
    ("answer", "why"),
    [("five", "could not find a number"), ("between 5 and 10 kg", "more than one value"), ("5 mm", "not a mass unit"),
     ("500", "outside the plausible range"), ("0", "not a positive"), ("-5 kg", "not a positive")],
)  # fmt: skip
def test_bad_answers_are_rejected_with_what_is_expected(answer, why):
    with pytest.raises(InputError) as e:
        LUGGAGE.parse(answer)
    assert why in str(e.value) and "between 0.5 and 50 kg" in str(e.value)


def test_ask_loop_reasks_until_the_answer_is_valid():
    answers, shown = iter(["five", "500", "rated luggage mass is 5 kg"]), []
    msg = collect_inputs([LUGGAGE], read=lambda _: next(answers), write=shown.append)
    assert msg.startswith("Engineer inputs (checked): rated_luggage_mass = 5 kg")
    assert sum("Not accepted" in s for s in shown) == 2
    assert collect_inputs([LUGGAGE], read=lambda _: "", write=shown.append) is None


def test_tool_rejects_implausible_input_and_records_what_is_pending(tmp_path):
    s = Session(out_dir=tmp_path)
    s.get_clause(GetClauseArgs(clause_id="DVP-FR-04"))
    assert [n.name for n in s.pending] == ["rated_luggage_mass"]
    bad = s.call("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 500}})
    assert "outside the plausible range" in bad["error"]
    ok = s.call("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": "5 kg"}})
    assert ok["status"] == "staged" and ok["engineer_inputs"] == {"rated_luggage_mass": "5 kg"}


def test_missing_solver_ends_the_run_with_a_message_not_a_traceback(tmp_path, monkeypatch):
    monkeypatch.setattr(ccx_mod, "find_ccx", lambda: None)
    backend = ScriptedBackend([
        AssistantTurn("", [ToolCall("apply_load_case", {"clause_id": "DVP-FR-03"})]),
        AssistantTurn("", [ToolCall("solve", {})]),
    ])  # fmt: skip
    res, _, _ = run_agent("cornering check", backend, session=Session(out_dir=tmp_path))
    assert res.stop_reason == "tool_error" and "CalculiX not found" in res.answer


def test_find_ccx_finds_a_prepomax_install(tmp_path, monkeypatch):
    monkeypatch.delenv("CCX_PATH", raising=False)
    monkeypatch.setattr(ccx_mod.shutil, "which", lambda _: None)
    assert ccx_mod.find_ccx([tmp_path]) is None
    exe = tmp_path / "PrePoMax" / "PrePoMax v3.0.0" / "Solver" / "ccx_dynamic.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    assert Path(ccx_mod.find_ccx([tmp_path])) == exe
