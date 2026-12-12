"""Capture DVP Copilot states for an edited demo: a screenshot per state (2x) plus element boxes (CSS px)."""

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL, OUT = sys.argv[1], Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
W, H = 1440, 900
states: list[dict] = []


def box(loc):
    try:
        if loc.count() and loc.first.is_visible():
            b = loc.first.bounding_box()
            return [b["x"], b["y"], b["width"], b["height"]] if b else None
    except Exception:  # noqa: BLE001 - a missing element just means no box
        return None
    return None


def capture(pg, name, **extra):
    cols = pg.locator('[data-testid="stMain"] [data-testid="stColumn"]')
    boxes = {
        "chat_col": box(cols.nth(0)),
        "trace_col": box(cols.nth(1)),
        "result_col": box(cols.nth(2)),
        "chat_input": box(pg.locator('[data-testid="stChatInput"]')),
        "last_msg": box(pg.locator('[data-testid="stChatMessage"]').last),
        "table": box(pg.locator('[data-testid="stDataFrame"]')),
        "plot": box(cols.nth(2).locator("img")),
        "status": box(pg.locator('[data-testid="stStatusWidget"], [data-testid="stExpander"]').first),
        "sidebar": box(pg.locator('[data-testid="stSidebar"]')),
    }
    for label in ["Passes", "Needs an input", "Fails", "Fix it", "Out of scope", "New conversation"]:
        boxes["btn:" + label] = box(pg.get_by_role("button", name=label, exact=True))
    calls = (
        pg.locator('[data-testid="stMain"] [data-testid="stColumn"]')
        .nth(1)
        .locator('[data-testid="stExpander"]')
    )
    boxes["calls"] = [box(calls.nth(i)) for i in range(calls.count())]
    for k, text in extra.pop("texts", {}).items():
        boxes[k] = box(pg.get_by_text(text))
    path = OUT / f"{len(states):03d}_{name}.png"
    pg.screenshot(path=str(path))
    states.append({"name": name, "img": path.name, "t": time.time(), "boxes": boxes, **extra})
    (OUT / "states.json").write_text(json.dumps(states, indent=1))


def wait_for(pg, text, name):
    t0 = time.time()
    loc = pg.get_by_text(text).first
    i = 0
    while not loc.is_visible():
        if i % 3 == 0:
            capture(pg, f"{name}_wait", waited=time.time() - t0)
        i += 1
        pg.wait_for_timeout(3000)
    pg.wait_for_timeout(1500)
    return time.time() - t0


def type_in(pg, text, name):
    box_ = pg.get_by_placeholder("Ask for a durability check")
    box_.click()
    for i in range(0, len(text), 2):
        box_.type(text[i : i + 2])
        capture(pg, f"{name}_typing", typed=text[: i + 2])
    box_.press("Enter")


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
    pg.goto(URL)
    pg.get_by_role("button", name="Needs an input").wait_for()
    pg.mouse.move(W - 5, 5)
    pg.wait_for_timeout(1500)
    capture(pg, "start")

    pg.get_by_role("button", name="Needs an input").click()
    pg.mouse.move(W - 5, 5)
    pg.wait_for_timeout(800)
    capture(pg, "s1_clicked")
    w = wait_for(pg, "Expected: rated_luggage_mass", "s1")
    capture(pg, "s1_asked", waited=w, texts={"expected": "Expected: rated_luggage_mass"})
    type_in(pg, "five", "s1_five")
    wait_for(pg, "Not accepted", "s1_five")
    capture(pg, "s1_rejected", texts={"rejected": "Not accepted"})
    type_in(pg, "the rated luggage mass is 5 kg", "s1_5kg")
    pg.wait_for_timeout(800)
    capture(pg, "s1_5kg_sent")
    w = wait_for(pg, "DVP-FR-04: PASS", "s1_solve")
    capture(pg, "s1_pass", waited=w, texts={"summary": "DVP-FR-04: PASS"})

    pg.get_by_role("button", name="New conversation").click()
    pg.mouse.move(W - 5, 5)
    pg.wait_for_timeout(1500)
    capture(pg, "s2_new")
    pg.get_by_role("button", name="Fails").click()
    pg.mouse.move(W - 5, 5)
    pg.wait_for_timeout(800)
    capture(pg, "s2_clicked")
    w = wait_for(pg, "DVP-FR-05: FAIL", "s2")
    capture(pg, "s2_fail", waited=w, texts={"summary": "DVP-FR-05: FAIL"})
    pg.get_by_role("button", name="Fix it").click()
    pg.mouse.move(W - 5, 5)
    pg.wait_for_timeout(800)
    capture(pg, "s3_clicked")
    w = wait_for(pg, "DVP-FR-05: PASS", "s3")
    capture(pg, "s3_pass", waited=w, texts={"summary": "DVP-FR-05: PASS"})
    # the apply_load_case call, opened, to show the gauge change the agent passed
    first_call = (
        pg.locator('[data-testid="stMain"] [data-testid="stColumn"]')
        .nth(1)
        .locator('[data-testid="stExpander"]')
        .first
    )
    first_call.click()
    pg.mouse.move(W - 5, 5)
    pg.wait_for_timeout(1200)
    capture(pg, "s3_call_open", texts={"gauge": '"top"'})
    first_call.click()
    pg.wait_for_timeout(800)

    pg.get_by_role("button", name="Out of scope").click()
    pg.mouse.move(W - 5, 5)
    w = wait_for(pg, "does not do fatigue life", "s4")
    capture(pg, "s4_refused", waited=w, texts={"refusal": "does not do fatigue life"})
    b.close()
print(len(states), "states")
