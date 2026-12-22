"""M6 demo web app: viewer data, step labels, the replay scripts and the streaming endpoint."""

import json

import numpy as np
import pytest
from starlette.testclient import TestClient

from dvp_copilot import export_demo, web
from dvp_copilot.dvp import spec_from_clause
from dvp_copilot.frame import load_model
from dvp_copilot.plot import field_data, model_data
from dvp_copilot.run_clause import run_spec
from dvp_copilot.schemas import Gauge


def test_viewer_field_matches_the_verdict(ccx, tmp_path):
    spec = spec_from_clause("DVP-FR-05", gauges={"top": Gauge(od=38.0, t=3.2)})
    _, run, _ = run_spec(spec, tmp_path)
    f = field_data(spec, run.dat)
    model = load_model()
    assert len(f["elements"]) == len(f["von_mises"]) == len(model.elements)
    assert len(f["nodes"]) == len(f["disp"]) == len(model.nodes)
    assert max(f["von_mises"]) == pytest.approx(run.max_von_mises, rel=1e-6)
    assert max(np.linalg.norm(f["disp"], axis=1)) == pytest.approx(run.max_displacement, rel=1e-6)
    assert f["gauges"]["top"] == [38.0, 3.2]  # the viewer draws the requested tube size
    assert {c["set"] for c in f["constraints"]} == {"SWINGARM_PIVOT"} and f["loads"][0]["direction"] == "+y"
    json.dumps(f)


def test_model_data_is_the_baseline_frame():
    m = model_data()
    assert len(m["elements"]) == len(m["groups"]) == len(load_model().elements)


def test_step_view_says_what_happened():
    v = web.step_view(
        {"tool": "run_checks", "arguments": {}, "result": [{"passed": True}, {"passed": False}]}
    )
    assert (v["ok"], v["detail"]) == (False, "1 of 2 checks passed")
    v = web.step_view(
        {"tool": "get_clause", "arguments": {"clause_id": "DVP-FR-04"}, "result": {"error": "boom"}}
    )
    assert not v["ok"] and v["detail"] == "boom"
    v = web.step_view({"tool": "apply_load_case", "arguments": {},
                       "result": {"status": "missing_input", "missing": ["rated_luggage_mass"]}})  # fmt: skip
    assert not v["ok"] and "rated_luggage_mass" in v["detail"]


EXPECTED = {"passes": ("DVP-FR-03", "PASS"), "needs_input": ("DVP-FR-04", "PASS"), "fails": ("DVP-FR-05", "FAIL"),
            "fix_it": ("DVP-FR-05", "PASS"), "out_of_scope": (None, None)}  # fmt: skip


@pytest.mark.parametrize("demo", list(web.DEMOS))
def test_replay_demos_end_where_the_live_runs_did(demo, ccx, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "REPLAY_PAUSE", 0)
    app = web.App(tmp_path)
    app.reset("replay", demo)
    for text in web.DEMOS[demo]["messages"]:
        events = []
        app.send(text, events.append)
    done = events[-1]
    assert done["type"] == "done"
    s = done["summary"]
    clause, overall = EXPECTED[demo]
    assert s.get("clause", {}).get("id") == clause
    assert s.get("results", {}).get("overall") == overall
    assert (done["field"] is not None) == (overall is not None)
    if overall:
        files = s["results"]["files"]
        assert files["bdf"].endswith(".bdf") and files["hwascii"].endswith(".hwascii")
        assert all(e["type"] in ("thinking", "tool", "done") for e in events)


def test_server_streams_a_replay_run(ccx, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "REPLAY_PAUSE", 0)
    client = TestClient(web.create_app(tmp_path))
    assert "DVP Copilot" in client.get("/").text
    assert client.get("/static/vendor/three.module.min.js").status_code == 200  # works offline: no CDN
    for url in ("/", "/static/app.js"):  # alfred's M7 try: after an update the browser still showed the old page
        assert client.get(url).headers["cache-control"] == "no-cache"
    info = client.get("/api/info").json()
    assert set(info["demos"]) == set(web.DEMOS) and info["frame"]["elements"]
    assert client.post("/api/new", json={"mode": "replay", "demo": "fails"}).json() == {"ok": True}
    lines = client.post("/api/send", json={"text": web.DEMOS["fails"]["messages"][0]}).text.splitlines()
    events = [json.loads(x) for x in lines]
    tools = [e["tool"] for e in events if e["type"] == "tool"]
    assert tools[-1] == "solve" and events[-1]["summary"]["results"]["overall"] == "FAIL"


def test_guide_lists_every_clause_and_the_limits():
    g = web.guide()
    by_id = {c["id"]: c for c in g["clauses"]}
    assert len(by_id) == 6 and all(c["acceptance"] for c in by_id.values())
    assert by_id["DVP-FR-04"]["inputs"] == ["Rated luggage mass, 0.5 to 50 kg"]
    assert by_id["DVP-FR-05"]["acceptance"] == ["HEAD y displacement <= 8.5 mm"]
    assert by_id["DVP-FR-01"]["acceptance"] == ["max von Mises <= yield / 1.5 (236.7 MPa)"]  # 355 / 1.5
    assert "fatigue life" in g["unsupported"] and "top" in g["model"]["groups"]
    assert all(d["about"] for d in web.DEMOS.values())


def test_static_export_records_every_demo_and_needs_no_server(ccx, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "REPLAY_PAUSE", 0)
    export_demo.export(tmp_path / "demo")
    text = (tmp_path / "demo" / "recorded.json").read_text(encoding="utf-8")
    data = json.loads(text)
    for demo, (clause, overall) in EXPECTED.items():
        runs = data["runs"][demo]
        assert len(runs) == len(web.DEMOS[demo]["messages"])
        seconds, done = runs[-1][-1]
        assert seconds < 15  # a visitor waits this long: the one-time surrogate fit must not be in the recording
        assert done["type"] == "done" and done["summary"].get("clause", {}).get("id") == clause
        assert done["summary"].get("results", {}).get("overall") == overall
    assert "/tmp" not in text and str(tmp_path) not in text  # no local folders on a public page
    html = (tmp_path / "demo" / "index.html").read_text(encoding="utf-8")
    assert 'src="/static' not in html and 'href="/static' not in html
    assert (tmp_path / "demo" / "vendor" / "THREE_LICENSE").exists()
