"""The M3 demo video (Streamlit page): python tools/demo/editor.py <cap-folder> <out.mp4> [--preview]."""

import sys

import videokit as vk

vk.init(sys.argv[1], sys.argv[2], "--preview" in sys.argv)
from videokit import FULL, Video, bx, cam_for, center, waited

v = Video()
v.card(
    "DVP Copilot",
    "Durability checks from plain English. A local LLM plans; tested tools build, check and solve "
    "the CalculiX model and judge it against the DVP clause.",
    4.0,
)

v.name = "start"
v.caption = (
    "The page",
    (
        "Chat on the left, every tool call the agent makes in the middle, the verdict and the frame "
        "plot on the right. Example requests are in the sidebar."
    ),
)
v.go("start", 0.5)
for key in ("chat_col", "trace_col", "result_col"):
    v.spotlight(bx("start", key), 1.6)

v.caption = None
v.card(
    "A missing input",
    "The luggage overload clause needs a number that is not in the request.",
    2.6,
    "SCENE 1 OF 3",
)
v.name, v.cam = "start", FULL
v.caption = (
    "Ask in plain English",
    'Request: "Check the rear subframe for the pillion and luggage overload case".',
)
v.move(center(bx("start", "btn:Needs an input")))
v.click(then="s1_clicked")
v.hold(1.0)
v.caption = (
    "The agent works through tools",
    ("It searches the DVP sheet, reads clause DVP-FR-04 and finds that the rated luggage mass is missing."),
)
v.timelapse("s1", "s1_asked", 3.0, waited("s1_asked"), hl=bx("s1_asked", "trace_col"))
v.zoom(cam_for(bx("s1_asked", "expected"), pad=70, min_w=760))
v.caption = ("It asks instead of guessing", "The page adds what it expects: a mass in kg between 0.5 and 50.")
v.spotlight(bx("s1_asked", "expected") or bx("s1_asked", "last_msg"), 4.5)
v.zoom(FULL, 0.7)
v.caption = ("A bad answer", 'We type "five" in words.')
v.move(center(bx("s1_asked", "chat_input")))
v.click()
v.type("s1_five", 0.8)
v.go("s1_rejected")
v.zoom(cam_for(bx("s1_rejected", "last_msg"), pad=70, min_w=760))
v.caption = (
    "Checked in code, not by the LLM",
    ("No number found, so the page explains what it needs and asks again. The model is not called."),
)
v.spotlight(bx("s1_rejected", "last_msg"), 4.5)
v.zoom(FULL, 0.7)
v.caption = (
    "A valid answer, in plain words",
    '"the rated luggage mass is 5 kg" is parsed to 5 kg and range-checked.',
)
v.type("s1_5kg", 1.6)
v.go("s1_5kg_sent")
v.caption = (
    "Stage, check, solve",
    (
        "The agent stages the clause's loads and constraints, the pre-solve checks run, "
        "and CalculiX solves the frame."
    ),
)
v.timelapse("s1_solve", "s1_pass", 3.0, waited("s1_pass"), hl=bx("s1_pass", "trace_col"))
v.zoom(cam_for(bx("s1_pass", "table"), pad=60, min_w=640))
v.caption = (
    "DVP-FR-04: PASS",
    (
        "Stress and displacement are each below their limits. The verdict table comes from "
        "the solver results, not from the LLM's text."
    ),
)
v.spotlight(bx("s1_pass", "table"), 4.5)
v.zoom(cam_for(bx("s1_pass", "plot"), pad=40, min_w=640))
v.caption = (
    "Where the stress is",
    (
        "Von Mises stress on the deformed frame; dashed lines are the undeformed frame "
        "and the dot marks the peak."
    ),
)
v.spotlight(bx("s1_pass", "plot"), 4.0)
v.zoom(FULL, 0.7)

v.caption = None
v.card(
    "A failing check, then the fix",
    "Steering head lateral stiffness, then a thicker top tube.",
    2.6,
    "SCENE 2 OF 3",
)
v.name, v.cam = "s1_pass", FULL
v.caption = ("Start a new conversation", "Each scenario starts fresh, which keeps the local model fast.")
v.move(center(bx("s1_pass", "btn:New conversation")))
v.click(then="s2_new")
v.caption = ("Ask for the stiffness check", 'Request: "Check the steering head lateral stiffness".')
v.move(center(bx("s2_new", "btn:Fails")))
v.click(then="s2_clicked")
v.timelapse("s2", "s2_fail", 3.0, waited("s2_fail"), hl=bx("s2_fail", "trace_col"))
v.zoom(cam_for(bx("s2_fail", "table"), pad=60, min_w=640))
v.caption = ("DVP-FR-05: FAIL", "The steering head moves 9.13 mm sideways; the clause allows 8.5 mm.")
v.spotlight(bx("s2_fail", "table"), 4.5)
v.zoom(FULL, 0.7)
v.caption = ("Try a fix", 'Request: "Run the check again with the top tube at 38 mm OD x 3.2 mm wall".')
v.move(center(bx("s2_fail", "btn:Fix it")))
v.click(then="s3_clicked")
v.timelapse("s3", "s3_pass", 3.0, waited("s3_pass"), hl=bx("s3_pass", "trace_col"))
v.zoom(cam_for(bx("s3_pass", "table"), pad=60, min_w=640))
v.caption = (
    "DVP-FR-05: PASS",
    (
        "8.20 mm with the thicker top tube, under the 8.5 mm limit. Both solves stay in the "
        "Solve list for comparison."
    ),
)
v.spotlight(bx("s3_pass", "table"), 4.5)
v.zoom(FULL, 0.7)

v.caption = None
v.card("Out of scope", "A question no clause covers.", 2.4, "SCENE 3 OF 3")
v.name, v.cam = "s3_pass", FULL
v.caption = ("A fatigue question", 'Request: "Can you tell me the fatigue life of this model?"')
v.move(center(bx("s3_pass", "btn:Out of scope")))
v.click(then="s4_refused")
v.zoom(cam_for(bx("s4_refused", "last_msg"), pad=40, min_w=760))
v.caption = (
    "Refused, with no verdict",
    (
        "Every clause is a static check, so a fatigue question gets no solve and no "
        "PASS/FAIL. This is decided in code before the model runs."
    ),
)
v.spotlight(bx("s4_refused", "last_msg"), 5.0)
v.zoom(FULL, 0.7)

v.caption = None
v.card(
    "What you saw",
    "The LLM picks tools and arguments. Code checks every input, builds the CalculiX deck, runs five "
    "model checks and judges the result. Synthetic DVP data · local model, no API key · "
    "github.com/AlfredChettiar/dvp-copilot",
    5.0,
)
v.close()
