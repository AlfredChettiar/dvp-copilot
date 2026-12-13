"""The portfolio demo video of the M6 web app, from capture_web.py's live-mode states:
python tools/demo/web_editor.py <cap-folder> <out.mp4> [--preview]
"""

import sys

import videokit as vk

PAGE = (1440, 810)
vk.init(sys.argv[1], sys.argv[2], "--preview" in sys.argv, page=PAGE, full=(0.0, 0.0, *PAGE),
        accent=(242, 183, 5), bg=(27, 36, 51))  # fmt: skip
from videokit import FULL, Video, bx, cam_for, center, waited

LIVE = "Local model, qwen3:8b on Ollama"


def clip(b, area=(0, 0, *PAGE)):
    """A box cut to the visible area (a long card runs below the fold of the chat log)."""
    x0, y0 = max(b[0], area[0]), max(b[1], area[1])
    x1, y1 = min(b[0] + b[2], area[0] + area[2]), min(b[1] + b[3], area[1] + area[3])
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


def ask(v, sub, typing, wait):
    """Click the chat box, type the request, then fast-forward the model's run to where it lands."""
    v.cam, start = FULL, first(f"{sub}_type")
    box = bx(start, "composer")
    v.caption = None
    v.go(start, 0.3)  # a new conversation starts from a clear chat
    v.move(center(box))
    v.click()
    # zoom in on the chat box while the request is typed; the caption keeps clear of it
    v.avoid, v.caption = (box,), typing
    v.zoom(cam_for(box, pad=24, min_w=720), 0.7)  # about 2x: close enough to read, wide enough for context
    n = len([s for s in vk.order if s["name"].startswith(f"{sub}_type")])
    v.play(f"{sub}_type", max(1.6, 0.06 * n * 4))
    v.hold(0.8)
    v.zoom(FULL, 0.6)
    v.avoid = ()
    v.go(f"{sub}_run_000", 0.2)
    v.caption = wait
    secs = waited(f"{sub}_landed")
    v.timelapse(
        sub, f"{sub}_landed", 5.0 if secs > 20 else 2.0, secs, hl=bx(f"{sub}_landed", "chat"), label=LIVE
    )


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
v.spotlight(bx("guide", "guide_table"), 4.0)
v.go("guide_limits", 0.4)
v.caption = (
    "And its limits",
    "Fatigue, modal, buckling, thermal and crash questions are refused. Missing loads are asked for, never invented.",
)
v.spotlight(clip(bx("guide_limits", "guide")), 3.8)
v.go("live", 0.4)
v.caption = ("Live mode", "qwen3:8b runs locally through Ollama and plans every step. No API key, no cloud.")
v.spotlight(bx("live", "mode"), 2.6)

v.caption = None
v.card("A check that passes", "Typed in plain English, no form to fill.", 2.4, "1 OF 4")
ask(
    v,
    "s1",
    ("A question, not a command", "The engineer never names a clause, a load or a tool."),
    (
        "The agent at work",
        "Each tool call shows up as a plain-English step: find the clause, read it, load the model, stage the load case, check, solve.",
    ),
)
v.go("s1_done", 0.4)
card = clip(bx("s1_done", "card"), bx("s1_done", "log"))
v.zoom(cam_for(card, pad=30, min_w=760))
v.caption = (
    "The summary",
    "Built from the tool results, not the model's text: the clause, the load case it set up, the model checks and the verdict.",
)
v.spotlight(card, 4.5)
v.zoom(FULL, 0.6)
badge = bx("s1_done", "badge")
v.caption = ("PASS", "Peak von Mises 229.8 MPa against a limit of 236.7 MPa (yield 355 / 1.5): 97% used.")
v.spotlight(badge, 3.0)

v.caption = None
v.card("Post-processing", "The solved frame opens in the 3D viewer.", 2.4, "2 OF 4")
v.name, v.cam = "s1_done", FULL
view = bx("s1_done", "viewer")
v.zoom(cam_for(view, pad=0, min_w=view[2]))
v.caption = (
    "Contour on the deformed shape",
    "Banded von Mises with its legend and the max and min element. Dashed grey: the undeformed frame.",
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
v.caption = ("Orbit, pan and zoom", "A real 3D scene: 191 beam elements drawn at their tube diameters.")
v.play("s1_orbit", 3.2)
v.caption = ("Switch the result", "Displacement magnitude, or X, Y and Z, each with its own legend.")
v.name = last("s1_orbit")
v.move(center(bx("s1_umag", "contour")))
v.click(then="s1_umag")
v.hold(2.0)
v.go("s1_vm", 0.3)
v.caption = ("Show only what matters", "A threshold fades every tube below the chosen stress.")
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
v.card("A failing check, then the fix", "A follow-up in the same conversation.", 2.4, "3 OF 4")
ask(
    v,
    "s2",
    (
        "Steering head stiffness",
        "The clause applies 1 kN sideways at the steering head and allows 8.5 mm of deflection.",
    ),
    ("The agent at work", "It finds the stiffness clause and stages its load case on its own."),
)
v.caption = (
    "FAIL",
    "The head moves 9.134 mm sideways, 107% of the limit. The viewer opens on that displacement.",
)
v.spotlight(bx("s2_landed", "viewer"), 4.0)
ask(
    v,
    "s2b",
    ("Ask for a fix, in words", '"Run it again with the top tube at 38 mm OD x 3.2 mm wall."'),
    (
        "The agent at work",
        "A surrogate screens the change first (an estimate, never a verdict), then CalculiX solves it.",
    ),
)
v.go("s2_done", 0.3)
tubes = bx("s2_done", "tubes")
if tubes:
    v.zoom(cam_for(tubes, pad=60, min_w=760))
    v.caption = (
        "Only the change asked for",
        "The load case is still the clause's own; the one change is the top tube the engineer named.",
    )
    v.spotlight(tubes, 3.2)
    v.zoom(FULL, 0.5)
v.go("s2_card_results", 0.4)
crit = bx("s2_card_results", "crit")
v.zoom(cam_for(crit, pad=50, min_w=760))
v.caption = ("PASS", "8.199 mm against 8.5 mm with the thicker top tube.")
v.spotlight(crit, 3.4)
v.zoom(FULL, 0.6)

v.caption = None
v.card("It asks instead of guessing", "And it knows what it cannot answer.", 2.4, "4 OF 4")
ask(
    v,
    "s3",
    (
        "A missing input",
        "The pillion and luggage clause needs the rated luggage mass, which the request does not give.",
    ),
    ("The agent at work", "It finds the clause, sees the missing value and stops to ask."),
)
v.caption = (
    "It asks, with the unit and the range",
    "The answer is parsed and range-checked in code before the model sees it.",
)
v.spotlight(bx("s3_landed", "reply"), 3.4)
ask(
    v,
    "s3b",
    ("The engineer answers", '"The rated luggage mass is 5 kg."'),
    ("The agent at work", "Staged with 5 kg, checked and solved."),
)
v.go("s3_done", 0.3)
v.caption = ("PASS", "Stress and displacement both under their limits.")
v.spotlight(bx("s3_done", "badge"), 2.6)
ask(
    v,
    "s4",
    ("Out of scope", "A fatigue question."),
    ("Refused in code", "A static check cannot answer it."),
)
v.go("s4_done", 0.3)
v.caption = ("Out of scope", "No solve and no verdict: the scope guard answers before the model runs a tool.")
v.spotlight(bx("s4_done", "reply"), 4.0)

v.caption = None
v.card(
    "What you saw",
    "Plain-English requests. The LLM only chooses tools and arguments; tested code builds the CalculiX deck, "
    "checks the model and judges the result. Synthetic DVP data, open-source solver, local model, no API key. "
    "github.com/AlfredChettiar/dvp-copilot",
    6.0,
)
v.close()
