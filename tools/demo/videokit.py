"""Video kit for the demo videos: plays captured page states (a screenshot plus element boxes per state) as an
edited video with a cursor, clicks, spotlight highlights, zooms, captions, chapter cards and labelled time-lapses.
Renders 1920x1080 frames with Pillow and pipes them to ffmpeg (or writes preview stills only).

Call init() first; the story scripts (editor.py, web_editor.py) then drive a Video."""

from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FPS = 30
OW, OH = 1920, 1080
CSS_W, CSS_H = 1440, 900  # captured page size in CSS px
FULL = (0.0, 40.0, 1440.0, 810.0)  # camera rect in CSS px (16:9)
ACCENT = (245, 158, 11)
BG = (15, 23, 42)
CAP = OUT = None
PREVIEW = False
order: list[dict] = []
states: dict[str, dict] = {}


def init(cap, out, preview=False, page=(1440, 900), full=FULL, accent=ACCENT, bg=BG):
    """Load the captured states. ``full`` is the camera rect that shows the whole page."""
    global CAP, OUT, PREVIEW, CSS_W, CSS_H, FULL, ACCENT, BG, order, states
    CAP, OUT, PREVIEW = Path(cap), Path(out), preview
    (CSS_W, CSS_H), FULL, ACCENT, BG = page, full, accent, bg
    order = json.loads((CAP / "states.json").read_text())
    seen: dict[str, int] = {}
    for s in order:  # repeated names (typing, waits) get a #n suffix so each keeps its own screenshot
        n = seen.get(s["name"], 0)
        seen[s["name"]] = n + 1
        if n:
            s["name"] = f"{s['name']}#{n}"
    states = {s["name"]: s for s in order}
    shot.cache_clear()


def font(size, bold=False):
    fonts = os.environ.get("DEMO_FONTS", "")  # folder with IBM Plex Sans TTFs, to match the web app
    names = ["IBM_Plex_Sans_wght_600.ttf", "segoeuib.ttf", "arialbd.ttf"] if bold else \
        ["IBM_Plex_Sans_wght_400.ttf", "segoeui.ttf", "arial.ttf"]  # fmt: skip
    for name in names:
        try:
            return ImageFont.truetype(
                str(Path(fonts) / name) if fonts and name.startswith("IBM") else name, size
            )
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
    w = min(max(w, min_w, h * 16 / 9), CSS_W)  # never wider than the page: no black bands
    h = w * 9 / 16
    cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
    x = min(max(cx - w / 2, 0), CSS_W - w)
    y = min(max(cy - h * 0.42, 0), CSS_H - h)
    return (x, y, w, h)


def to_out(p, cam):
    return ((p[0] - cam[0]) * OW / cam[2], (p[1] - cam[1]) * OH / cam[3])


def box_out(b, cam):
    (x0, y0), (x1, y1) = to_out((b[0], b[1]), cam), to_out((b[0] + b[2], b[1] + b[3]), cam)
    return (x0, y0, x1, y1)


CURSOR = [(0, 0), (0, 34), (9, 26), (15, 40), (21, 37), (15, 24), (27, 24)]


def render(
    name,
    cam,
    cursor=None,
    hl=None,
    hl_a=0.0,
    caption=None,
    badge=None,
    ripple=None,
    fade_from=None,
    fade=0.0,
    avoid=(),
):
    src = shot(name)
    s = src.width / CSS_W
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
    by = 30  # badge top; it drops below a caption that sits at the top
    if caption:
        title, sub = caption
        lines = wrap(sub, F_CAP, 1500)
        h = 70 + 44 * len(lines)
        # bottom by default; top when that hides less of the cursor, the highlight or the area being worked on
        keep = [box_out(b, cam) for b in [*avoid, hl] if b]
        if cursor is not None:
            p = to_out(cursor, cam)
            keep.append((p[0] - 30, p[1] - 30, p[0] + 60, p[1] + 70))

        def hidden(top):
            return sum(max(0, min(r[3], top + h) - max(r[1], top)) * max(0, min(r[2], OW - 110) - max(r[0], 110))
                       for r in keep)  # fmt: skip

        top = min([OH - h - 50, 40], key=hidden)
        if TOP.get(caption):  # once a caption has moved up it stays up: no jumping back and forth
            top = 40
        TOP[caption] = top == 40
        by = top + h + 16 if top == 40 else 30
        d.rounded_rectangle([110, top, OW - 110, top + h], 22, fill=(17, 24, 39, 236))
        d.rectangle([110, top, 122, top + h], fill=ACCENT + (255,))
        d.text((156, top + 22), title, font=F_CAP_B, fill=ACCENT)
        for i, ln in enumerate(lines):
            d.text((156, top + 72 + 44 * i), ln, font=F_CAP, fill=(241, 245, 249))
    if badge:
        tw = d.textlength(badge, font=F_BADGE)
        d.rounded_rectangle([OW - tw - 90, by, OW - 30, by + 62], 31, fill=(17, 24, 39, 230))
        d.ellipse([OW - tw - 70, by + 20, OW - tw - 48, by + 42], fill=ACCENT + (255,))
        d.text((OW - tw - 38, by + 14), badge, font=F_BADGE, fill=(255, 255, 255))
    return img


TOP: dict = {}  # caption -> it has been drawn at the top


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
        self.avoid = ()  # boxes (CSS px) the captions keep clear of, e.g. the chat box while typing
        self.writer = None
        self.n = 0
        if not PREVIEW:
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
                avoid=self.avoid,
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
                    avoid=self.avoid,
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
                    avoid=self.avoid,
                )
            )

    def move(self, to, secs=0.9):
        a, k = self.cursor, int(secs * FPS)
        for i in range(k):
            t = ease((i + 1) / k)
            arc = math.sin(t * math.pi) * 30
            self.cursor = (a[0] + (to[0] - a[0]) * t, a[1] + (to[1] - a[1]) * t - arc)
            self.emit(render(self.name, self.cam, self.cursor, caption=self.caption, avoid=self.avoid))
        self.cursor = to

    def click(self, then=None):
        k = int(0.45 * FPS)
        for i in range(k):
            name = then if (then and i > k // 3) else self.name
            self.emit(
                render(name, self.cam, self.cursor, caption=self.caption, ripple=i / k, avoid=self.avoid)
            )
        if then:
            self.name = then

    def go(self, name, secs=0.12):
        k = int(secs * FPS)
        for i in range(k):
            self.emit(
                render(
                    name,
                    self.cam,
                    self.cursor,
                    caption=self.caption,
                    fade_from=self.name,
                    fade=(i + 1) / k,
                    avoid=self.avoid,
                )
            )
        self.name = name

    def zoom(self, cam, secs=0.9, hide_cursor=True):
        a, k = self.cam, int(secs * FPS)
        cur = None if hide_cursor else self.cursor
        for i in range(k):
            self.cam = lerp(a, cam, ease((i + 1) / k))
            self.emit(render(self.name, self.cam, cur, caption=self.caption, avoid=self.avoid))
        self.cam = cam

    def type(self, prefix, secs):
        names = [s["name"] for s in order if s["name"].startswith(prefix + "_typing")]
        per = max(int(secs * FPS / max(len(names), 1)), 2)
        for n in names:
            self.name = n
            self.emit(render(n, self.cam, self.cursor, caption=self.caption, avoid=self.avoid), per)

    def play(self, prefix, secs, hl=None, badge=None, cursor=False):
        """Play the captured states whose name starts with prefix (a burst of frames) evenly over secs."""
        names = [s["name"] for s in order if s["name"].startswith(prefix)]
        k = int(secs * FPS)
        for i in range(k):
            self.name = names[min(int(i / k * len(names)), len(names) - 1)]
            cur = self.cursor if cursor and self.cam == FULL else None
            self.emit(
                render(self.name, self.cam, cur, hl, 1.0 if hl else 0, self.caption, badge, avoid=self.avoid)
            )

    def timelapse(self, prefix, final, secs, waited, hl=None, label="Local model on a laptop CPU"):
        names = [s["name"] for s in order if s["name"].startswith(prefix + "_wait")] or [self.name]
        idx = [i for i, s in enumerate(order) if s["name"].startswith(prefix + "_wait")]
        frames = [order[i] for i in idx] or [states[self.name]]
        k = int(secs * FPS)
        for i in range(k):
            f = frames[min(int(i / k * len(frames)), len(frames) - 1)]
            real = waited * (i + 1) / k
            badge = f"{label} · {int(real // 60)}:{int(real % 60):02d} real time · sped up"
            self.emit(
                render(
                    f["name"] if names else self.name,
                    self.cam,
                    None,
                    hl,
                    1.0 if hl else 0,
                    self.caption,
                    badge,
                    avoid=self.avoid,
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
