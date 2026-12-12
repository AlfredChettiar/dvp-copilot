"""The portfolio demo video of the M6 web app, from capture_web.py's states:
python tools/demo/web_editor.py <cap-folder> <out.mp4> [--preview]
"""

import sys

import videokit as vk

PAGE = (1440, 810)
vk.init(sys.argv[1], sys.argv[2], "--preview" in sys.argv, page=PAGE, full=(0.0, 0.0, *PAGE),
        accent=(242, 183, 5), bg=(27, 36, 51))  # fmt: skip
from videokit import FULL, Video, bx, cam_for, center

REPLAY = "Replay: scripted model turns, real tools and CalculiX solve"


def clip(b):
    """A box cut to the visible page (a long card runs below the fold)."""
    x0, y0 = max(b[0], 0), max(b[1], 0)
    x1, y1 = min(b[0] + b[2], PAGE[0]), min(b[1] + b[3], PAGE[1])
    return [x0, y0, x1 - x0, y1 - y0]


def union(*bs):
    bs = [b for b in bs if b]
    x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs)
    x1, y1 = max(b[0] + b[2] for b in bs), max(b[1] + b[3] for b in bs)
    return [x0, y0, x1 - x0, y1 - y0]


def first(prefix):
    return next(s["name"] for s in vk.order if s["name"].startswith(prefix))


def last(prefix):
    return [s["name"] for s in vk.order if s["name"].startswith(prefix)][-1]


def run(v, scene, label, secs, caption):
    """Open the examples, click one, and play the agent's run (typing, steps, the result growing in)."""
    v.cam = FULL
    v.go(f"{scene}_examples", 0.3)
    v.move(center(bx(f"{scene}_examples", "ex:" + label)))
    v.click(then=first(f"{scene}_run"))
    v.caption = caption
    v.play(f"{scene}_run", secs, badge=REPLAY)


v = Video()
v.card(
    "DVP Copilot",
    "An engineer asks for a durability check in plain English. A local LLM plans the work; tested tools build "
    "the CalculiX deck, check it, solve it and judge it against the design verification plan.",
    5.0,
)

v.name, v.cam = "start", FULL
v.caption = ("The app", "Left: a 3D results viewer. Right: the agent at work, step by step, then a summary.")
v.go("start", 0.5)
v.spotlight(bx("start", "viewer"), 2.0)
v.spotlight(bx("start", "chat"), 2.0)
v.caption = ("What it can check", "One button opens the scope: what the tool supports and what it refuses.")
v.move(center(bx("start", "guide_btn")))
v.click(then="guide")
v.caption = (
    "Six DVP checks",
    "Synthetic clauses for a motorcycle frame, each with its pass limit and the inputs it needs.",
)
v.spotlight(bx("guide", "guide_table"), 4.2)
v.go("guide_limits", 0.4)
v.caption = (
    "And its limits",
    "Fatigue, modal, buckling, thermal and crash questions are refused. Missing loads are asked for, never invented.",
)
v.spotlight(clip(bx("guide_limits", "guide")), 4.2)

v.caption = None
v.card("A check that passes", '"Will the frame survive hard cornering?"', 2.6, "1 OF 4")
run(
    v,
    "s1",
    "Passes",
    8.0,
    (
        "The agent at work",
        "Each tool call shows up as a plain-English step: find the clause, read it, load the model, stage the load case, check, solve.",
    ),
)
v.go("s1_done", 0.3)
card = clip(bx("s1_done", "card"))
v.zoom(cam_for(card, pad=30, min_w=760))
v.caption = (
    "The summary",
    "Built from the tool results, not the model's text: the clause, the load case it set up, the model checks and the verdict.",
)
v.spotlight(card, 4.5)
v.zoom(FULL, 0.6)
v.go("s1_card_results", 0.4)
res = union(bx("s1_card_results", "kpis"), bx("s1_card_results", "crit"))
v.zoom(cam_for(res, pad=40, min_w=760))
v.caption = ("PASS", "Peak von Mises 229.8 MPa against a limit of 236.7 MPa (yield 355 / 1.5): 97% used.")
v.spotlight(res, 4.0)
v.zoom(FULL, 0.6)

v.caption = None
v.card("Post-processing, HyperView style", "The solved frame opens in the viewer.", 2.4, "2 OF 4")
v.name, v.cam = "s1_done", FULL
view = bx("s1_done", "viewer")
v.zoom(cam_for(view, pad=0, min_w=view[2]))
v.caption = (
    "Contour on the deformed shape",
    "Banded von Mises with its legend and the max and min element. Dashed white: the undeformed frame.",
)
v.spotlight(union(bx("s1_done", "legend"), bx("s1_done", "hud")), 3.2)
v.caption = ("Hotspots", "The three highest-stressed regions are labelled with value, tube and element id.")
v.hold(2.6)
v.zoom(FULL, 0.5)
v.caption = ("Probe", "Click any tube to read its element id, tube size, stress and node displacements.")
pt = vk.states["s1_probe"]["point"]
v.move(tuple(pt))
v.click(then="s1_probe")
v.spotlight(bx("s1_probe", "probe"), 2.6)
v.caption = (
    "Orbit, pan and zoom",
    "The model is a real 3D scene: 191 beam elements drawn at their tube diameters.",
)
v.play("s1_orbit", 3.2)
v.caption = ("Switch the result", "Displacement magnitude, or X, Y and Z, each with its own legend.")
v.name = last("s1_orbit")
v.move(center(bx("s1_umag", "contour")))
v.click(then="s1_umag")
v.hold(2.0)
v.go("s1_vm", 0.3)
v.caption = ("Show only what matters", "A threshold greys out every tube below the chosen stress.")
v.move(center(bx("s1_vm", "thr")))
v.play("s1_thr_0", 2.6, cursor=True)
v.go("s1_thr_off_000", 0.3)
v.caption = (
    "Animate the deformation",
    "The frame moves between undeformed and deformed, so the load path is easy to see.",
)
v.move(center(bx("s1_thr_off_000", "animate")))
v.click(then=first("s1_anim"))
v.play("s1_anim", 3.0)
v.caption = ("Standard views", "Iso, side, front and top, plus fit.")
v.move(center(bx(last("s1_anim"), "view_side")))
v.click(then="s1_side")
v.hold(1.6)

v.caption = None
v.card("A failing check, then the fix", '"Check the steering head lateral stiffness"', 2.6, "3 OF 4")
run(
    v,
    "s2",
    "Fails",
    6.0,
    (
        "Steering head stiffness",
        "1 kN sideways at the steering head; the clause allows 8.5 mm of deflection.",
    ),
)
v.go("s2_done", 0.3)

v.caption = (
    "FAIL",
    "The head moves 9.134 mm sideways, 107% of the limit. The viewer opens on that displacement, with the steering head in red.",
)
v.spotlight(bx("s2_done", "viewer"), 4.5)
v.caption = None
run(
    v,
    "s3",
    "Fix it",
    6.5,
    (
        "Ask for a thicker top tube",
        '"...with the top tube at 38 mm OD x 3.2 mm wall". A surrogate screens it first (an estimate, never a verdict), then CalculiX solves it.',
    ),
)
v.go("s3_done", 0.3)
tubes = bx("s3_done", "tubes")
if tubes:
    v.zoom(cam_for(tubes, pad=60, min_w=760))
    v.caption = (
        "Only the change asked for",
        "The load case is still the clause's own; the one change is the top tube the engineer named.",
    )
    v.spotlight(tubes, 3.2)
    v.zoom(FULL, 0.5)
v.go("s3_card_results", 0.4)
crit = bx("s3_card_results", "crit")
v.zoom(cam_for(crit, pad=50, min_w=760))
v.caption = ("PASS", "8.199 mm against 8.5 mm. The thicker top tube is visibly thicker in the viewer too.")
v.spotlight(crit, 3.6)
v.zoom(FULL, 0.6)

v.caption = None
v.card(
    "It asks instead of guessing",
    '"Check the rear subframe for the pillion and luggage overload case"',
    2.6,
    "4 OF 4",
)
run(
    v,
    "s4",
    "Needs an input",
    5.0,
    ("A missing input", "The clause needs the rated luggage mass, which the request does not give."),
)
v.go("s4_asked", 0.3)
ask = bx("s4_asked", "reply")
v.caption = (
    "It asks, with the unit and the range",
    "The answer is parsed and range-checked in code before the model sees it.",
)
v.spotlight(ask, 3.4)
v.move(center(bx("s4_asked", "next")))
v.click(then=first("s4b_run"))
v.caption = ("Answered: 5 kg", "Staged, checked, solved: PASS on stress and on displacement.")
v.play("s4b_run", 4.0, badge=REPLAY)
v.go("s4_done", 0.3)
v.hold(1.8)
v.caption = (
    "Out of scope",
    '"Can you tell me the fatigue life of this model?" is refused in code: a static check cannot answer it, so there is no solve and no verdict.',
)
v.go("s5_examples", 0.3)
v.move(center(bx("s5_examples", "ex:Out of scope")))
v.click(then="s5_done")
v.spotlight(bx("s5_done", "reply"), 4.2)

v.caption = None
v.card(
    "What you saw",
    "The LLM only chooses tools and arguments. Tested code builds the CalculiX deck, checks the model and judges "
    "the result, which opens in a 3D viewer and as .bdf and .hwascii files for HyperView. Synthetic DVP data, "
    "local model, no API key. github.com/AlfredChettiar/dvp-copilot",
    6.0,
)
v.close()
