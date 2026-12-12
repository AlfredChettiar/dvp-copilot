"""Edit the captured DVP Copilot states into a narrated demo video: cursor, clicks, spotlight highlights, zooms,
captions, chapter cards and labelled time-lapses. Renders 1920x1080 frames with Pillow; encodes with
imageio-ffmpeg when available, else writes preview stills only."""

from __future__ import annotations

import json
import math
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CAP = Path(sys.argv[1])
OUT = Path(sys.argv[2])
PREVIEW = "--preview" in sys.argv
FPS = 30
OW, OH = 1920, 1080
FULL = (0.0, 40.0, 1440.0, 810.0)  # camera rect in CSS px (16:9)
ACCENT = (245, 158, 11)
BG = (15, 23, 42)

order = json.loads((CAP / "states.json").read_text())
_seen: dict[str, int] = {}
for _s in order:  # repeated names (typing, waits) get a #n suffix so each keeps its own screenshot
    n = _seen.get(_s["name"], 0)
    _seen[_s["name"]] = n + 1
    if n:
        _s["name"] = f"{_s['name']}#{n}"
states = {s["name"]: s for s in order}


def font(size, bold=False):
    for name in ["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


F_CAP, F_CAP_B, F_BADGE = font(30), font(34, True), font(26, True)
F_TITLE, F_SUB, F_CHAP = font(84, True), font(36), font(64, True)


@lru_cache(maxsize=12)
def shot(name: str) -> Image.Image:
    return Image.open(CAP / states[name]["img"]).convert("RGB")


def bx(name, key, i=None):
    b = states[name]["boxes"][key]
    return b[i] if i is not None else b


def center(b):
    return (b[0] + b[2] / 2, b[1] + b[3] / 2)


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def cam_for(b, pad=40, min_w=560):
    """A 16:9 camera rect around box b (CSS px), kept inside the page."""
    x, y, w, h = b[0] - pad, b[1] - pad, b[2] + 2 * pad, b[3] + 2 * pad
    h *= 1.25  # room below the box for the caption
    w = max(w, min_w, h * 16 / 9)
    h = w * 9 / 16
    cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
    x = min(max(cx - w / 2, 0), 1440 - w)
    y = min(max(cy - h * 0.42, 0), 900 - h)
    return (x, y, w, h)


def to_out(p, cam):
    return ((p[0] - cam[0]) * OW / cam[2], (p[1] - cam[1]) * OH / cam[3])


def box_out(b, cam):
    (x0, y0), (x1, y1) = to_out((b[0], b[1]), cam), to_out((b[0] + b[2], b[1] + b[3]), cam)
    return (x0, y0, x1, y1)


CURSOR = [(0, 0), (0, 34), (9, 26), (15, 40), (21, 37), (15, 24), (27, 24)]


def render(
    name, cam, cursor=None, hl=None, hl_a=0.0, caption=None, badge=None, ripple=None, fade_from=None, fade=0.0
):
    src = shot(name)
    s = src.width / 1440
    crop = src.crop(
        (int(cam[0] * s), int(cam[1] * s), int((cam[0] + cam[2]) * s), int((cam[1] + cam[3]) * s))
    )
    img = crop.resize((OW, OH), Image.BILINEAR)
    if fade_from is not None and fade < 1:
        prev = render(fade_from, cam)
        img = Image.blend(prev, img, ease(fade))
    d = ImageDraw.Draw(img, "RGBA")
    if hl is not None and hl_a > 0:
        r = box_out(hl, cam)
        r = (r[0] - 10, r[1] - 10, r[2] + 10, r[3] + 10)
        shade = Image.new("L", (OW, OH), int(110 * hl_a))
        ImageDraw.Draw(shade).rounded_rectangle(r, 14, fill=0)
        img.paste((10, 14, 24), mask=shade)
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle(r, 14, outline=ACCENT + (int(255 * hl_a),), width=5)
    if ripple is not None and cursor is not None:
        rt = ripple
        p = to_out(cursor, cam)
        rad = 14 + 46 * rt
        d.ellipse(
            [p[0] - rad, p[1] - rad, p[0] + rad, p[1] + rad], outline=ACCENT + (int(255 * (1 - rt)),), width=6
        )
    if cursor is not None:
        p = to_out(cursor, cam)
        pts = [(p[0] + x * 1.15, p[1] + y * 1.15) for x, y in CURSOR]
        d.polygon([(x + 3, y + 3) for x, y in pts], fill=(0, 0, 0, 90))
        d.polygon(pts, fill=(255, 255, 255, 255), outline=(17, 17, 17, 255), width=2)
    if badge:
        tw = d.textlength(badge, font=F_BADGE)
        d.rounded_rectangle([OW - tw - 90, 30, OW - 30, 92], 31, fill=(17, 24, 39, 230))
        d.ellipse([OW - tw - 70, 50, OW - tw - 48, 72], fill=ACCENT + (255,))
        d.text((OW - tw - 38, 44), badge, font=F_BADGE, fill=(255, 255, 255))
    if caption:
        title, sub = caption
        lines = wrap(sub, F_CAP, 1500)
        h = 70 + 44 * len(lines)
        # the caption moves to the top when the cursor works near the bottom, so it never hides the click
        top = 40 if cursor is not None and to_out(cursor, cam)[1] > OH - h - 90 else OH - h - 50
        d.rounded_rectangle([110, top, OW - 110, top + h], 22, fill=(17, 24, 39, 236))
        d.rectangle([110, top, 122, top + h], fill=ACCENT + (255,))
        d.text((156, top + 22), title, font=F_CAP_B, fill=ACCENT)
        for i, ln in enumerate(lines):
            d.text((156, top + 72 + 44 * i), ln, font=F_CAP, fill=(241, 245, 249))
    return img


def wrap(text, f, width):
    words, lines, cur = text.split(), [], ""
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for w in words:
        t = (cur + " " + w).strip()
        if probe.textlength(t, font=f) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + [cur] if cur else lines


class Video:
    def __init__(self):
        self.frames: list[Image.Image] = []
        self.cam, self.cursor, self.caption, self.name = FULL, (720.0, 450.0), None, order[0]["name"]
        self.writer = None
        self.n = 0
        if not PREVIEW:
            import os
            import subprocess

            exe = os.environ.get("FFMPEG", "ffmpeg")
            self.writer = subprocess.Popen(
                [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
                 "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "20",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)  # fmt: skip
        self.stills: list[tuple[float, Image.Image]] = []

    def emit(self, img, count=1):
        if self.writer:
            data = img.tobytes()
            for _ in range(count):
                self.writer.stdin.write(data)
        if self.n % (FPS * 2) < count or count > FPS:
            self.stills.append((self.n / FPS, img))
        self.n += count

    def hold(self, secs, hl=None, badge=None):
        self.emit(
            render(
                self.name,
                self.cam,
                self.cursor if self.cam == FULL else None,
                hl,
                1.0 if hl else 0,
                self.caption,
                badge,
            ),
            int(secs * FPS),
        )

    def spotlight(self, hl, secs, badge=None):
        k = int(0.4 * FPS)
        for i in range(k):
            self.emit(
                render(
                    self.name,
                    self.cam,
                    self.cursor if self.cam == FULL else None,
                    hl,
                    ease(i / k),
                    self.caption,
                    badge,
                )
            )
        self.hold(max(secs - 0.8, 0.1), hl, badge)
        for i in range(k):
            self.emit(
                render(
                    self.name,
                    self.cam,
                    self.cursor if self.cam == FULL else None,
                    hl,
                    1 - ease(i / k),
                    self.caption,
                    badge,
                )
            )

    def move(self, to, secs=0.9):
        a, k = self.cursor, int(secs * FPS)
        for i in range(k):
            t = ease((i + 1) / k)
            arc = math.sin(t * math.pi) * 30
            self.cursor = (a[0] + (to[0] - a[0]) * t, a[1] + (to[1] - a[1]) * t - arc)
            self.emit(render(self.name, self.cam, self.cursor, caption=self.caption))
        self.cursor = to

    def click(self, then=None):
        k = int(0.45 * FPS)
        for i in range(k):
            name = then if (then and i > k // 3) else self.name
            self.emit(render(name, self.cam, self.cursor, caption=self.caption, ripple=i / k))
        if then:
            self.name = then

    def go(self, name, secs=0.12):
        k = int(secs * FPS)
        for i in range(k):
            self.emit(
                render(
                    name, self.cam, self.cursor, caption=self.caption, fade_from=self.name, fade=(i + 1) / k
                )
            )
        self.name = name

    def zoom(self, cam, secs=0.9, hide_cursor=True):
        a, k = self.cam, int(secs * FPS)
        cur = None if hide_cursor else self.cursor
        for i in range(k):
            self.cam = lerp(a, cam, ease((i + 1) / k))
            self.emit(render(self.name, self.cam, cur, caption=self.caption))
        self.cam = cam

    def type(self, prefix, secs):
        names = [s["name"] for s in order if s["name"].startswith(prefix + "_typing")]
        per = max(int(secs * FPS / max(len(names), 1)), 2)
        for n in names:
            self.name = n
            self.emit(render(n, self.cam, self.cursor, caption=self.caption), per)

    def timelapse(self, prefix, final, secs, waited, hl=None):
        names = [s["name"] for s in order if s["name"].startswith(prefix + "_wait")] or [self.name]
        idx = [i for i, s in enumerate(order) if s["name"].startswith(prefix + "_wait")]
        frames = [order[i] for i in idx] or [states[self.name]]
        k = int(secs * FPS)
        for i in range(k):
            f = frames[min(int(i / k * len(frames)), len(frames) - 1)]
            real = waited * (i + 1) / k
            badge = (
                f"Local model on a laptop CPU · {int(real // 60)}:{int(real % 60):02d} real time · sped up"
            )
            self.emit(
                render(
                    f["name"] if names else self.name,
                    self.cam,
                    None,
                    hl,
                    1.0 if hl else 0,
                    self.caption,
                    badge,
                )
            )
        self.go(final)

    def card(self, title, sub=None, secs=2.6, chapter=None):
        k = int(secs * FPS)
        for i in range(k):
            a = min(ease(i / (0.35 * FPS)), ease((k - i) / (0.35 * FPS)))
            img = Image.new("RGB", (OW, OH), BG)
            d = ImageDraw.Draw(img, "RGBA")
            for y in range(0, OH, 4):
                d.line([(0, y), (OW, y)], fill=(30, 41, 59, int(60 * y / OH)), width=4)
            c = tuple(int(v * a) for v in (255, 255, 255))
            if chapter:
                d.text((180, 340), chapter, font=F_BADGE, fill=tuple(int(v * a) for v in ACCENT))
            d.text((180, 430), title, font=F_CHAP if chapter else F_TITLE, fill=c)
            if sub:
                for j, ln in enumerate(wrap(sub, F_SUB, 1500)):
                    d.text(
                        (182, 560 + 52 * j), ln, font=F_SUB, fill=tuple(int(v * a) for v in (148, 163, 184))
                    )
            d.rectangle([180, 400 + 0, 180 + int(120 * a), 406], fill=ACCENT)
            self.emit(img)

    def close(self):
        if self.writer:
            self.writer.stdin.close()
            assert self.writer.wait() == 0, "ffmpeg failed"
        for t, img in self.stills[:: max(len(self.stills) // 24, 1)]:
            img.resize((960, 540)).save(OUT.parent / f"still_{t:06.1f}.jpg", quality=85)
        print(f"{self.n} frames, {self.n / FPS:.1f} s")


def waited(name):
    return states[name].get("waited", 120.0)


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
