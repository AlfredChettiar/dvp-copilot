"""DVP Copilot demo page: chat | tool-call trace | result plot and PASS/FAIL table.

Run from the repo root:  .venv\\Scripts\\streamlit run app\\streamlit_app.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import ollama
import streamlit as st

from dvp_copilot.backends.ollama import DEFAULT_MODEL, OllamaBackend, problem
from dvp_copilot.plot import frame_figure
from dvp_copilot.run_clause import RUNS
from dvp_copilot.ui import Conversation

EXAMPLES = {
    "Passes": "Will the frame survive hard cornering?",
    "Needs an input": "Check the rear subframe for the pillion and luggage overload case",
    "Fails": "Check the steering head lateral stiffness",
    "Fix it": "Run the steering head lateral stiffness check again with the top tube at 38 mm OD x 3.2 mm wall",
    "Out of scope": "Can you tell me the fatigue life of this model?",
}

st.set_page_config(page_title="DVP Copilot", layout="wide")

with st.sidebar:
    st.header("DVP Copilot")
    st.caption("A local LLM plans; tested tools build the CalculiX deck, check it, solve it and judge it against "
               "the DVP clause. All DVP data is synthetic.")  # fmt: skip
    model = st.text_input("Ollama model", DEFAULT_MODEL)
    retrieval = st.toggle("BM25 retrieval", value=True)
    if st.button("New conversation", width="stretch") or "conv" not in st.session_state:
        out = Path(os.environ.get("DVP_APP_OUT", RUNS / "app"))  # run.bat points this at its results folder
        st.session_state.conv = Conversation(OllamaBackend(model), retrieval=retrieval, out_dir=out)
    st.subheader("Try")
    for label, text in EXAMPLES.items():
        if st.button(label, help=text, width="stretch"):
            st.session_state.queued = text

conv: Conversation = st.session_state.conv
conv.backend = OllamaBackend(model)
conv.retrieval = conv.session.retrieval = retrieval

if issue := problem(model):
    st.error(issue)

chat_col, trace_col, result_col = st.columns([1.1, 0.9, 1.4], gap="medium")

with chat_col:
    st.subheader("Chat")
    box = st.container(height=560)
    for m in conv.chat:
        box.chat_message(m["role"]).markdown(m["content"])
    typed = st.chat_input("Ask for a durability check, or answer the agent's question")

text = typed or st.session_state.pop("queued", None)

with trace_col:
    st.subheader("Tool calls")
    if text:
        with st.status("Agent working (about 0.5 to 3 minutes on CPU)...", expanded=True) as status:
            n = [0]

            def show(entry: dict) -> None:
                n[0] += 1
                status.write(f"**[{n[0]}] {entry['tool']}**")

            try:
                res = conv.send(text, on_tool=show)
            except (ConnectionError, ollama.ResponseError) as e:  # Ollama not running or model not pulled
                conv.chat.append({"role": "assistant", "content": f"Could not reach the model: {e}. {problem(model) or ''}"})
                res = None
            status.update(label=f"Done: {res.stop_reason}" if res else "Stopped", state="complete")
        st.rerun()
    if conv.traces and conv.traces[-1]:
        for i, call in enumerate(conv.traces[-1], 1):
            with st.expander(f"[{i}] {call['tool']}"):
                st.caption("arguments")
                st.code(json.dumps(call["arguments"], indent=1), language="json")
                st.caption("result")
                st.code(json.dumps(call["result"], indent=1, default=str)[:4000], language="json")
    else:
        st.caption("Each tool call the agent makes, with its arguments and result, shows here.")

with result_col:
    st.subheader("Result")
    if not conv.solved:
        st.caption("The frame plot and the PASS/FAIL table appear after a solve.")
    else:
        names = [f"{i + 1}. {s.clause_id} ({s.result['overall']})" for i, s in enumerate(conv.solved)]
        pick = st.selectbox("Solve", names, index=len(names) - 1)
        run = conv.solved[names.index(pick)]
        r = run.result
        st.markdown(f"**{run.clause_id}: {r['overall']}**  ·  max von Mises {r['max_von_mises_MPa']} MPa "
                    f"({r['max_von_mises_group']})  ·  max displacement {r['max_displacement_mm']} mm")  # fmt: skip
        st.dataframe(
            [{"criterion": v["criterion"], "value": round(v["value"], 2), "limit": round(v["limit"], 2),
              "unit": v["unit"], "verdict": "PASS" if v["passed"] else "FAIL"} for v in r["verdicts"]],
            hide_index=True, width="stretch",
        )  # fmt: skip
        fig, _ = frame_figure(run.spec, r["files"]["dat"])
        st.pyplot(fig, clear_figure=True)
        with st.expander("Checks"):
            st.dataframe([{"check": c["name"], "passed": c["passed"], "message": c["message"]} for c in r["checks"]],
                         hide_index=True, width="stretch")  # fmt: skip
        with st.expander("Files (open the .bdf and .hwascii in HyperView)"):
            for kind, path in r["files"].items():
                st.code(f"{kind}: {path}", language="text")
