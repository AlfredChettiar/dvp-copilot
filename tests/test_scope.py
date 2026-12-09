"""Out-of-scope requests (alfred's fatigue question, 9 Dec 2026): refuse in code, never give an unrelated verdict."""

import pytest
import yaml

from dvp_copilot.agent import run_agent
from dvp_copilot.backends import AssistantTurn, ToolCall
from dvp_copilot.backends.scripted import ScriptedBackend
from dvp_copilot.cli import grade
from dvp_copilot.frame import ROOT
from dvp_copilot.scope import unsupported
from dvp_copilot.tools import Session

# what qwen3:8b did with "can you tell me the fatigue life of this model": solved the static engine-mount clause
FR06_SOLVE = [
    AssistantTurn("", [ToolCall("search_dvp", {"query": "fatigue life of this model"})]),
    AssistantTurn("", [ToolCall("apply_load_case", {"clause_id": "DVP-FR-06"})]),
    AssistantTurn("", [ToolCall("solve", {})]),
    AssistantTurn("DVP-FR-06 PASS", []),
]


@pytest.mark.parametrize(
    ("text", "kind"),
    [("can you tell me the fatigue life of this model", "fatigue life"), ("How many cycles will it survive?", "fatigue life"),
     ("What is the first natural frequency of the frame?", "modal or vibration analysis"),
     ("Will the down tube buckle?", "buckling"), ("thermal expansion of the frame", "thermal analysis")],
)  # fmt: skip
def test_unsupported_analyses_are_recognised(text, kind):
    assert unsupported(text) == kind


def test_supported_requests_are_not_refused():
    requests = yaml.safe_load((ROOT / "bench" / "m2_requests.yaml").read_text(encoding="utf-8"))
    for r in requests:
        if r["category"] != "out_of_scope":
            assert unsupported(r["request"]) is None, r["request"]
    assert unsupported("Will the motorcycle frame survive hard cornering?") is None


def test_fatigue_request_is_refused_before_any_tool_call(tmp_path):
    res, _, _ = run_agent("can you tell me the fatigue life of this model", ScriptedBackend(list(FR06_SOLVE)),
                          session=Session(out_dir=tmp_path))  # fmt: skip
    assert (res.stop_reason, res.clause_id, res.overall, res.tool_calls) == ("out_of_scope", None, None, [])
    assert "does not do fatigue life" in res.answer
    assert grade(res, {"out_of_scope": True})[0]


def test_unsupported_search_query_stops_the_run(tmp_path):
    # the request itself names no analysis type, but the model searches for one
    res, _, _ = run_agent("how long will the frame last?", ScriptedBackend(list(FR06_SOLVE)),
                          session=Session(out_dir=tmp_path))  # fmt: skip
    assert (res.stop_reason, res.overall) == ("out_of_scope", None)
    assert [c["tool"] for c in res.tool_calls] == ["search_dvp"]
