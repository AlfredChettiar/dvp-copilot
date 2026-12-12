"""M3 app: frame plot, chat logic and a smoke test of the Streamlit page, all on the scripted backend."""

import io

import pytest

from dvp_copilot.backends import AssistantTurn, ToolCall
from dvp_copilot.backends.scripted import ScriptedBackend
from dvp_copilot.dvp import spec_from_clause
from dvp_copilot.frame import ROOT, load_model
from dvp_copilot.plot import frame_figure
from dvp_copilot.run_clause import run_spec
from dvp_copilot.ui import Conversation


def _t(*calls, content=""):
    return AssistantTurn(content, [ToolCall(n, a) for n, a in calls])


FR03 = [_t(("search_dvp", {"query": "hard cornering"})), _t(("apply_load_case", {"clause_id": "DVP-FR-03"})),
        _t(("solve", {})), _t(content="DVP-FR-03 PASS")]  # fmt: skip


def test_frame_figure_colours_every_beam_by_stress(ccx, tmp_path):
    spec = spec_from_clause("DVP-FR-03")
    _, run, _ = run_spec(spec, tmp_path)
    fig, scale = frame_figure(spec, run.dat)
    lines = fig.axes[0].collections[1]
    assert len(lines.get_array()) == len(load_model().elements)
    assert lines.get_array().max() == pytest.approx(run.max_von_mises, rel=1e-6)
    assert scale > 1
    fig.savefig(io.BytesIO(), format="png")


def test_conversation_checks_inputs_without_the_llm_then_solves(ccx, tmp_path):
    backend = ScriptedBackend([
        _t(("get_clause", {"clause_id": "DVP-FR-04"})),
        _t(("ask_engineer", {"question": "What is the rated luggage mass in kg (0.5 to 50)?"})),
        _t(("apply_load_case", {"clause_id": "DVP-FR-04", "inputs": {"rated_luggage_mass": 5}})),
        _t(("solve", {})),
        _t(content="DVP-FR-04 PASS"),
    ])  # fmt: skip
    conv = Conversation(backend, out_dir=tmp_path)
    res = conv.send("Check the luggage overload case")
    assert res.question and "Expected: rated_luggage_mass" in conv.chat[-1]["content"]
    assert conv.send("five") is None and conv.chat[-1]["content"].startswith("Not accepted")
    assert len(backend.turns) == 3  # the bad answer never reached the LLM
    res = conv.send("the rated luggage mass is 5 kg")
    assert (res.clause_id, res.overall) == ("DVP-FR-04", "PASS")
    assert [s.clause_id for s in conv.solved] == ["DVP-FR-04"]
    assert conv.session.pending == []


def test_a_later_question_does_not_reuse_the_previous_verdict(ccx, tmp_path):
    conv = Conversation(
        ScriptedBackend(FR03 + [_t(("ask_engineer", {"question": "Which clause?"}))]), out_dir=tmp_path
    )
    assert conv.send("hard cornering?").overall == "PASS"
    res = conv.send("and the side stand?")
    assert (res.stop_reason, res.overall) == ("asked_engineer", None)
    assert len(conv.solved) == 1


def test_streamlit_page_runs_a_request_end_to_end(ccx, monkeypatch):
    from streamlit.testing.v1 import AppTest

    import dvp_copilot.backends.ollama as ollama_backend

    monkeypatch.setattr(ollama_backend, "OllamaBackend", lambda *a, **k: ScriptedBackend(list(FR03)))
    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    next(b for b in at.button if b.label == "Passes").click().run()
    assert not at.exception
    assert any("DVP-FR-03 PASS" in m.markdown[0].value for m in at.chat_message)
    assert any("PASS" in md.value for md in at.markdown)


def test_ollama_problem_says_what_to_do(monkeypatch):
    # alfred's M3 try: every request said "Failed to connect to Ollama" with no hint why
    import ollama

    from dvp_copilot.backends import ollama as ob

    def down():
        raise ConnectionError("Failed to connect to Ollama")

    monkeypatch.setattr(ollama, "list", down)
    assert "Ollama is not running" in ob.problem("qwen3:8b")
    listing = type("L", (), {"models": [type("M", (), {"model": "llama3:latest"})()]})()
    monkeypatch.setattr(ollama, "list", lambda: listing)
    assert "ollama pull qwen3:8b" in ob.problem("qwen3:8b")
    listing.models.append(type("M", (), {"model": "qwen3:8b"})())
    assert ob.problem("qwen3:8b") is None
