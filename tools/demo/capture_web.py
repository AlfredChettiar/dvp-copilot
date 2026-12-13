"""Capture the M6 demo web app for the portfolio video: a screenshot per state (2x) plus element boxes (CSS px).

Live mode: the local model (Ollama, qwen3:8b) plans every step, so start Ollama and the app first:
    DVP_NO_BROWSER=1 python -m dvp_copilot.web
Then:  python tools/demo/capture_web.py http://localhost:8600 <cap-folder>
Requests are typed into the chat box. A scenario starts over (up to 3 times) if the model ends somewhere else.
Bursts (names ending in _NNN) are frames of something moving; web_editor.py plays them back as motion.
"""

import json
import math
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL, OUT = sys.argv[1], Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
W, H = 1440, 810  # 16:9, so the whole page is one camera rect
SLOW = 3  # stretch the page's own animations so a burst catches enough frames
states: list[dict] = []

SEL = {  # box name -> selector; the last visible match is used
    "viewer": ".viewer", "chat": ".chat", "log": "#log", "legend": "#legend", "badge": "#badge", "dock": "#dock",
    "hud": "#hud-title", "labels": "#labels .hot", "probe": "#probe", "mode": ".mode", "composer": "#composer",
    "contour": "#contour", "scale": "#scale", "hot": "#hot", "thr": "#thr", "animate": "#animate",
    "guide_btn": "#guide-open", "guide": "dialog#guide", "guide_table": "#guide-body table",
    "guide_close": "#guide-close", "examples": "#examples summary", "run": ".run", "card": ".card",
    "banner": ".card .banner", "kpis": ".card .kpis", "crit": ".card .crit", "files": ".card .files",
    "recap": ".card .recap", "next": ".next", "reply": ".msg.bot", "user_msg": ".msg.user",
    "view_side": "[data-view=side]", "view_top": "[data-view=top]", "view_iso": "[data-view=iso]",
}  # fmt: skip


BOXES_JS = """sel => Object.fromEntries(Object.entries(sel).map(([k, s]) => {
    const els = [...document.querySelectorAll(s)].filter((e) => e.getClientRects().length);
    const r = els.length ? els[els.length - 1].getBoundingClientRect() : null;
    return [k, r && r.width ? [r.x, r.y, r.width, r.height] : null];
}))"""


def box(loc):
    b = loc.first.bounding_box() if loc.count() else None
    return [b["x"], b["y"], b["width"], b["height"]] if b else None


def capture(pg, name, **extra):
    boxes = pg.evaluate(BOXES_JS, SEL)  # one round trip for every box
    for label in ["Passes", "Needs an input", "Fails", "Fix it", "Out of scope"]:
        boxes["ex:" + label] = box(pg.locator(".example", has_text=label))
    for k, text in extra.pop("texts", {}).items():
        boxes[k] = box(pg.get_by_text(text))
    path = OUT / f"{len(states):04d}_{name}.jpg"
    pg.screenshot(path=str(path), type="jpeg", quality=88)
    states.append({"name": name, "img": path.name, "t": time.time(), "boxes": boxes, **extra})
    (OUT / "states.json").write_text(json.dumps(states, indent=1))


def burst(pg, name, until, extra_ms=0, every=200, limit=90_000):
    """Capture frames until ``until()`` is true (then for extra_ms more); returns the seconds it took."""
    t0, i, done_at = time.time(), 0, None
    while (time.time() - t0) * 1000 < limit:
        capture(pg, f"{name}_{i:03d}")
        i += 1
        if done_at is None and until():
            done_at = time.time()
        if done_at is not None and (time.time() - done_at) * 1000 >= extra_ms:
            break
        pg.wait_for_timeout(every)
    return time.time() - t0


def last_is_any(pg, sel):
    return pg.evaluate("s => !!document.querySelector('#log').lastElementChild?.matches(s)", sel)


def type_request(pg, name, text):
    """Type into the chat box like a person, a frame every few characters, then send."""
    pg.click("#input")
    for i, ch in enumerate(text):
        pg.keyboard.type(ch)
        if i % 4 == 3 or i == len(text) - 1:
            capture(pg, f"{name}_type_{i:03d}")
        pg.wait_for_timeout(35)
    pg.keyboard.press("Enter")


def ask(pg, name, text, until_sel=".card", extra_ms=1400 * SLOW + 800):
    """Type a request and capture the live run until the log ends with ``until_sel`` (or a problem)."""
    type_request(pg, name, text)
    pg.wait_for_selector(".run", timeout=10_000)
    t0 = time.time()
    capture(pg, f"{name}_run_000")
    # the model thinks for minutes: a frame every 2 s is plenty, the editor time-lapses it
    burst(pg, f"{name}_wait", lambda: pg.evaluate("() => !document.querySelector('#send').disabled"),
          every=2000, limit=15 * 60_000)  # fmt: skip
    capture(pg, f"{name}_landed")
    pg.wait_for_timeout(extra_ms)
    ok = last_is_any(pg, until_sel) or (until_sel == ".card" and last_is_any(pg, ".card"))
    return ok, time.time() - t0


def verdict(pg):
    return pg.evaluate("() => document.querySelector('#badge:not([hidden])')?.textContent.slice(0, 4) ?? ''")


def new_conversation(pg):
    pg.click("text=New conversation")
    pg.wait_for_timeout(800)


def scenario(pg, name, steps, tries=3):
    """Run a conversation of (text, until_sel, check) steps, starting over when the model goes another way."""
    for attempt in range(tries):
        mark = len(states)
        good, waited = True, {}
        for k, (text, until_sel, check) in enumerate(steps):
            sub = name if k == 0 else f"{name}b"
            ok, secs = ask(pg, sub, text, until_sel)
            waited[sub] = secs
            if not (ok and check(pg)):
                good = False
                break
        if good:
            for st in states[mark:]:  # the editor labels each time-lapse with its real time
                for sub, secs in waited.items():
                    if st["name"].startswith(sub + "_"):
                        st["waited"] = secs
            (OUT / "states.json").write_text(json.dumps(states, indent=1))
            return
        print(f"{name}: attempt {attempt + 1} went another way, starting over", flush=True)
        del states[mark:]
        new_conversation(pg)
    raise SystemExit(f"{name}: the model did not reach the expected result in {tries} tries")


def orbit(pg, name, degrees, frames):
    for i in range(frames):
        pg.evaluate("""([a]) => { const { camera: c, controls: t } = window.dvp;
            const dx = c.position.x - t.target.x, dy = c.position.y - t.target.y;
            const cs = Math.cos(a), sn = Math.sin(a);
            c.position.x = t.target.x + dx * cs - dy * sn; c.position.y = t.target.y + dx * sn + dy * cs;
            t.update(); }""", [math.radians(degrees / frames)])  # fmt: skip
        pg.wait_for_timeout(60)
        capture(pg, f"{name}_{i:03d}")


def slider(pg, sel, values, name):
    for i, v in enumerate(values):
        pg.eval_on_selector(sel, "(e, v) => { e.value = v; e.dispatchEvent(new Event('input')); }", v)
        pg.wait_for_timeout(120)
        capture(pg, f"{name}_{i:03d}")


def tube_point(pg):
    """Screen point on the top hotspot's tube (its marker dot sits on the tube)."""
    b = box(pg.locator("#labels .hot .dot").first)
    return [b[0] + b[2] / 2, b[1] + b[3] / 2 + 3]


with sync_playwright() as p:
    # CHROMIUM: a browser binary (with software WebGL, for a machine without a GPU); else DEMO_CHANNEL, e.g. msedge
    exe = os.environ.get("CHROMIUM")
    sw = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if exe else []
    b = p.chromium.launch(executable_path=exe, channel=os.environ.get("DEMO_CHANNEL"), args=sw)
    pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
    pg.goto(URL)
    pg.wait_for_function("window.dvp && window.dvp.camera")
    pg.evaluate(f"window.dvp.slow = {SLOW}; window.dvp.frameMs = 90")
    pg.wait_for_timeout(1500)
    capture(pg, "start")

    # the guide: what it can check
    pg.click("#guide-open")
    pg.wait_for_timeout(500)
    capture(pg, "guide", texts={"limits_h": "What it will not do"})
    pg.locator("#guide-body h3", has_text="What it will not do").scroll_into_view_if_needed()
    pg.evaluate("document.querySelector('#guide').scrollTop = 1e6")
    pg.wait_for_timeout(400)
    capture(pg, "guide_limits", texts={"limits_h": "What it will not do", "ask_h": "What you can ask"})
    pg.click("#guide-close")
    pg.wait_for_timeout(300)

    # live mode: the local model plans every step
    pg.click(".mode button[data-mode=live]")
    pg.wait_for_timeout(2500)
    capture(pg, "live")

    # scene 1: passes, then post-processing
    scenario(
        pg, "s1", [("Will the frame survive hard cornering?", ".card", lambda pg: verdict(pg) == "PASS")]
    )
    capture(pg, "s1_done")
    pt = tube_point(pg)
    pg.mouse.click(*pt)
    pg.wait_for_timeout(400)
    capture(pg, "s1_probe", point=pt)
    orbit(pg, "s1_orbit", 70, 28)
    pg.select_option("#contour", "umag")
    pg.wait_for_timeout(400)
    capture(pg, "s1_umag")
    pg.select_option("#contour", "vm")
    pg.wait_for_timeout(300)
    capture(pg, "s1_vm")
    slider(pg, "#thr", [0, 15, 30, 45, 60, 70], "s1_thr")
    pg.wait_for_timeout(300)
    slider(pg, "#thr", [0], "s1_thr_off")
    pg.click("#animate")
    burst(pg, "s1_anim", lambda: True, extra_ms=3500, every=60)
    pg.click("#animate")
    pg.click("[data-view=side]")
    pg.wait_for_timeout(400)
    capture(pg, "s1_side")
    pg.click("[data-view=iso]")
    pg.wait_for_timeout(400)
    capture(pg, "s1_iso")

    # scene 2: fails, then the engineer asks for a thicker top tube in the same conversation
    new_conversation(pg)
    scenario(pg, "s2", [
        ("Check the steering head lateral stiffness", ".card", lambda pg: verdict(pg) == "FAIL"),
        ("Run it again with the top tube at 38 mm OD x 3.2 mm wall", ".card",
         lambda pg: verdict(pg) == "PASS" and pg.get_by_text("tubes changed").count() > 0),
    ])  # fmt: skip
    capture(pg, "s2_done", texts={"tubes": "tubes changed"})
    pg.locator(".card .kpis").last.scroll_into_view_if_needed()
    pg.wait_for_timeout(500)
    capture(pg, "s2_card_results")

    # scene 3: asks for a missing input, then solves with the answer
    new_conversation(pg)
    scenario(pg, "s3", [
        ("Check the rear subframe for the pillion and luggage overload case", ".msg.bot",
         lambda pg: pg.locator(".card").count() == 0),
        ("The rated luggage mass is 5 kg", ".card", lambda pg: verdict(pg) == "PASS"),
    ])  # fmt: skip
    capture(pg, "s3_done")

    # scene 4: out of scope
    new_conversation(pg)
    scenario(pg, "s4", [("Can you tell me the fatigue life of this model?", ".msg.bot",
                         lambda pg: pg.locator(".card").count() == 0)])  # fmt: skip
    capture(pg, "s4_done")
    b.close()
print(len(states), "states")
