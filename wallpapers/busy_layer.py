"""Procedural "busy" HUD background: dense panels, sparklines, rings, data tables and frame lines.

Original artwork (no logos or franchise marks), drawn with Pillow. Used behind the dashboard
wallpapers by dashboard_wallpaper.py. Same seed = same picture every run.

    from busy_layer import make
    img = make(3840, 1080, seed="ultrawide")
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

CYAN = (0, 214, 255)
BLUE = (30, 120, 255)
DIM = (0, 95, 150)
AMBER = (255, 170, 0)
BG_TOP, BG_BOT = (0, 6, 14), (0, 18, 34)
MONO = "/System/Library/Fonts/SFNSMono.ttf"

LABELS = ["SYS.NODE", "UPLINK", "THERMAL", "SECTOR", "GRID", "RELAY", "CORE", "SIGNAL", "ARRAY", "TRACE",
          "VECTOR", "BUFFER", "CACHE", "SHIELD.NET", "OPS", "LINK", "SCAN", "PING", "FLUX", "MATRIX",
          "DRIVE", "SAT.COM", "TELEMETRY", "DIAG", "POWER.BUS", "NAV", "ORBIT", "PULSE", "QUEUE", "KERNEL"]
TRACES: list = []  # circuit paths from the last make_circuit() call (the live wallpaper animates pulses along them)
STATUS = ["OK", "OK", "OK", "SYNC", "IDLE", "LIVE", "ACK", "RUN"]


def _font(size):
    try:
        return ImageFont.truetype(MONO, max(8, int(size)))
    except Exception:
        return ImageFont.load_default()


def _a(c, a):
    return (*c, int(max(0, min(1, a)) * 255))


class Painter:
    def __init__(self, w, h, seed, s):
        self.w, self.h, self.s = w, h, s
        self.r = random.Random(seed)
        self.img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    # ---------- primitives
    def chamfer(self, x, y, w, h, c, a=.6, cut=None, width=1):
        k = cut if cut is not None else min(w, h) * .12
        pts = [(x + k, y), (x + w, y), (x + w, y + h - k), (x + w - k, y + h), (x, y + h), (x, y + k), (x + k, y)]
        self.d.line(pts, fill=_a(c, a), width=max(1, int(width * self.s)), joint="curve")

    def text(self, x, y, t, size, c=CYAN, a=.7):
        self.d.text((x, y), t, font=_font(size * self.s), fill=_a(c, a))

    # ---------- widgets (each fills a box)
    def panel(self, x, y, w, h):
        r, s = self.r, self.s
        self.d.rectangle([x, y, x + w, y + h], fill=_a((0, 30, 55), .25))
        self.chamfer(x, y, w, h, CYAN, .45)
        self.d.rectangle([x + 4 * s, y + 4 * s, x + w * r.uniform(.3, .6), y + 16 * s], fill=_a(BLUE, .35))
        self.text(x + 7 * s, y + 4 * s, f"{r.choice(LABELS)} {r.randint(1, 99):02d}", 9, (220, 245, 255), .85)
        for i in range(3):
            self.d.rectangle([x + w - (12 + i * 9) * s, y + 6 * s, x + w - (6 + i * 9) * s, y + 12 * s],
                             fill=_a(CYAN if r.random() < .7 else AMBER, .7))
        return x + 6 * s, y + 22 * s, w - 12 * s, h - 28 * s

    def sparkline(self, x, y, w, h):
        r = self.r
        for _ in range(r.randint(1, 3)):
            n, v, pts = r.randint(30, 80), r.random(), []
            for i in range(n):
                v = min(1, max(0, v + r.uniform(-.18, .18)))
                pts.append((x + w * i / (n - 1), y + h * (1 - v)))
            c = r.choice([CYAN, CYAN, BLUE])
            self.d.polygon(pts + [(x + w, y + h), (x, y + h)], fill=_a(c, .08))
            self.d.line(pts, fill=_a(c, .8), width=max(1, int(1.2 * self.s)))
        self.d.line([(x, y + h), (x + w, y + h)], fill=_a(DIM, .7))

    def bars(self, x, y, w, h):
        r, n = self.r, self.r.randint(10, 28)
        bw = w / n
        for i in range(n):
            v = r.uniform(.1, 1)
            c = AMBER if v > .93 else CYAN
            self.d.rectangle([x + i * bw + 1, y + h * (1 - v), x + (i + 1) * bw - 2, y + h], fill=_a(c, .25 + .45 * v))

    def table(self, x, y, w, h):
        r, s = self.r, self.s
        lh = 12 * s
        for i in range(int(h / lh)):
            row = f"0x{r.randint(0, 0xFFFF):04X} {r.choice(LABELS)[:8]:<8} {r.choice(STATUS):<4} {r.uniform(0, 100):5.1f}%"
            self.text(x, y + i * lh, row[: max(4, int(w / (6.2 * s)))], 9, CYAN if i % 4 else (200, 240, 255), .55)

    def ring(self, x, y, w, h):
        r, s = self.r, self.s
        cx, cy, R = x + w / 2, y + h / 2, min(w, h) / 2 - 2
        for k in range(r.randint(3, 6)):
            rr = R * (1 - k * .16)
            if rr < 6:
                break
            a0 = r.uniform(0, 360)
            for _ in range(r.randint(1, 4)):
                span = r.uniform(20, 140)
                self.d.arc([cx - rr, cy - rr, cx + rr, cy + rr], a0, a0 + span,
                           fill=_a(r.choice([CYAN, BLUE, CYAN]), r.uniform(.4, .9)), width=max(1, int(r.choice([1, 2, 3]) * s)))
                a0 += span + r.uniform(10, 60)
        for t in range(0, 360, 10):
            a = math.radians(t)
            self.d.line([(cx + R * math.cos(a), cy + R * math.sin(a)), (cx + (R + 4 * s) * math.cos(a), cy + (R + 4 * s) * math.sin(a))],
                        fill=_a(DIM, .7))
        self.text(cx - 10 * s, cy - 7 * s, f"{r.randint(10, 99)}", 12, (230, 250, 255), .8)

    def matrix(self, x, y, w, h):
        r, c = self.r, 8 * self.s
        for i in range(int(w / c)):
            for j in range(int(h / c)):
                v = r.random()
                if v > .35:
                    self.d.rectangle([x + i * c, y + j * c, x + i * c + c - 2, y + j * c + c - 2], fill=_a(CYAN if v < .97 else AMBER, v * .45))

    def ruler(self, x, y, w, h):
        s = self.s
        my = y + h / 2
        self.d.line([(x, my), (x + w, my)], fill=_a(CYAN, .5))
        step = 8 * s
        for i in range(int(w / step) + 1):
            L = (10 if i % 10 == 0 else 5 if i % 5 == 0 else 2) * s
            self.d.line([(x + i * step, my - L), (x + i * step, my + L)], fill=_a(CYAN, .55))
            if i % 10 == 0:
                self.text(x + i * step + 2 * s, my + 6 * s, f"{i * 10:03d}", 8, DIM, .9)

    def radar(self, x, y, w, h):
        r, s = self.r, self.s
        cx, cy, R = x + w / 2, y + h / 2, min(w, h) / 2 - 2
        for k in (1, .66, .33):
            self.d.ellipse([cx - R * k, cy - R * k, cx + R * k, cy + R * k], outline=_a(DIM, .7))
        self.d.line([(cx - R, cy), (cx + R, cy)], fill=_a(DIM, .5))
        self.d.line([(cx, cy - R), (cx, cy + R)], fill=_a(DIM, .5))
        a = r.uniform(0, 6.28)
        self.d.pieslice([cx - R, cy - R, cx + R, cy + R], math.degrees(a), math.degrees(a) + 40, fill=_a(CYAN, .18))
        for _ in range(r.randint(3, 9)):
            rr, t = r.uniform(.1, .95) * R, r.uniform(0, 6.28)
            px, py = cx + rr * math.cos(t), cy + rr * math.sin(t)
            self.d.ellipse([px - 2 * s, py - 2 * s, px + 2 * s, py + 2 * s], fill=_a(AMBER if r.random() < .2 else CYAN, .9))

    def hexes(self, x, y, w, h):
        r, R = self.r, 9 * self.s
        dx, dy = R * 1.75, R * 1.5
        for j in range(int(h / dy)):
            for i in range(int(w / dx)):
                if r.random() < .55:
                    continue
                cx, cy = x + i * dx + (dx / 2 if j % 2 else 0) + R, y + j * dy + R
                pts = [(cx + R * math.cos(math.radians(60 * k + 30)), cy + R * math.sin(math.radians(60 * k + 30))) for k in range(6)]
                self.d.polygon(pts, outline=_a(CYAN, .5), fill=_a(CYAN, r.choice([0, 0, .12, .3])))

    def icons(self, x, y, w, h):
        r, s = self.r, self.s
        d = min(h, 26 * s)
        for i in range(int(w / (d * 1.5))):
            cx = x + i * d * 1.5 + d / 2
            self.d.ellipse([cx - d / 2, y, cx + d / 2, y + d], outline=_a(CYAN, .7), width=max(1, int(1.5 * s)))
            self.d.ellipse([cx - d / 5, y + d * .3, cx + d / 5, y + d * .7], fill=_a(r.choice([CYAN, BLUE]), .6))

    # ---------- composition
    def frames(self):
        """Big angular frame lines and corner brackets across the whole screen."""
        r, s, w, h = self.r, self.s, self.w, self.h
        for _ in range(int(6 + w * h / 400000)):
            x0, y0 = r.uniform(0, w), r.uniform(0, h)
            pts, x, y = [(x0, y0)], x0, y0
            for k in range(r.randint(2, 4)):
                if k % 2 == 0:
                    x += r.uniform(-.35, .35) * w
                else:
                    y += r.uniform(-.3, .3) * h
                q = 30 * s * r.choice([-1, 1])  # chamfer the turn
                pts.append((x, y))
            self.d.line(pts, fill=_a(r.choice([BLUE, CYAN, DIM]), r.uniform(.25, .55)), width=max(1, int(r.choice([1, 2, 3]) * s)))
            ex, ey = pts[-1]
            self.d.ellipse([ex - 3 * s, ey - 3 * s, ex + 3 * s, ey + 3 * s], fill=_a(CYAN, .8))
        L = 60 * s
        for (cx, cy, sx, sy) in [(8 * s, 8 * s, 1, 1), (w - 8 * s, 8 * s, -1, 1), (8 * s, h - 8 * s, 1, -1), (w - 8 * s, h - 8 * s, -1, -1)]:
            self.d.line([(cx, cy + sy * L), (cx, cy), (cx + sx * L, cy)], fill=_a(CYAN, .8), width=max(2, int(3 * s)))

    def fill(self):
        r, s, w, h = self.r, self.s, self.w, self.h
        cw, ch = 230 * s, 150 * s
        widgets = [self.sparkline, self.bars, self.table, self.ring, self.matrix, self.ruler,
                   self.radar, self.hexes, self.icons, self.sparkline, self.table, self.ring]
        taken = set()
        cols, rows = max(1, int(w / cw)), max(1, int(h / ch))
        for j in range(rows):
            for i in range(cols):
                if (i, j) in taken or r.random() < .12:
                    continue
                gw = 2 if i + 1 < cols and r.random() < .3 and (i + 1, j) not in taken else 1
                gh = 2 if j + 1 < rows and r.random() < .2 else 1
                for a in range(gw):
                    for b in range(gh):
                        taken.add((i + a, j + b))
                pad = 10 * s
                x, y = i * (w / cols) + pad, j * (h / rows) + pad
                bw, bh = gw * (w / cols) - 2 * pad, gh * (h / rows) - 2 * pad
                if r.random() < .75:
                    x, y, bw, bh = self.panel(x, y, bw, bh)
                if bw > 20 and bh > 20:
                    r.choice(widgets)(x, y, bw, bh)


def make_circuit(w: int, h: int, seed="hud", scale: float = 1.0) -> Image.Image:
    """Glowing circuit traces, light particles and faint big rings on a deep teal glow."""
    r, s = random.Random(seed), scale
    TRACES.clear()
    A = w * h / (s * s) / (1920 * 1080)   # screen area in points, so Retina art is not 4x as dense
    # deep teal glow in the middle fading to near-black
    small = Image.new("RGB", (64, 36))
    sp = small.load()
    for y in range(36):
        for x in range(64):
            d = math.hypot((x - 32) / 32, (y - 18) / 18)
            t = max(0.0, 1 - d / 1.25)
            sp[x, y] = (int(0 + 4 * t), int(8 + 46 * t * t), int(14 + 62 * t * t))
    bg = small.resize((w, h), Image.BICUBIC).convert("RGBA")

    lines = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lines)
    colors = [CYAN, CYAN, (0, 170, 230), BLUE]

    # circuit traces: mostly horizontal runs with 45-degree jogs, ending in a node dot
    for _ in range(int(55 * A)):
        x, y = r.uniform(-.05, 1.05) * w, r.uniform(0, 1) * h
        dirx = r.choice([-1, 1])
        pts = [(x, y)]
        for _ in range(r.randint(2, 6)):
            if r.random() < .6:
                x += dirx * r.uniform(60, 420) * s
            else:
                k = r.uniform(20, 120) * s * r.choice([-1, 1])
                x += dirx * abs(k)
                y += k
            pts.append((x, y))
        c, a = r.choice(colors), r.choice([.25, .35, .45, .6, .85])
        wd = max(1, int(r.choice([1, 1, 2, 2, 3]) * s))
        d.line(pts, fill=_a(c, a), width=wd, joint="curve")
        TRACES.append({"p": [[round(px, 1), round(py, 1)] for px, py in pts], "w": wd, "a": a})
        for (px, py) in (pts[0], pts[-1]):
            R = r.choice([2.5, 3.5, 5]) * s
            if r.random() < .5:
                d.ellipse([px - R, py - R, px + R, py + R], fill=_a(c, min(1, a + .2)))
            else:
                d.ellipse([px - R, py - R, px + R, py + R], outline=_a(c, min(1, a + .2)), width=max(1, int(1.5 * s)))
        if r.random() < .25:  # a few mid-trace taps
            px, py = pts[r.randint(1, len(pts) - 1)]
            d.ellipse([px - 2 * s, py - 2 * s, px + 2 * s, py + 2 * s], fill=_a(CYAN, .9))

    # short dashed rails and small square markers
    for _ in range(int(14 * A)):
        x, y, L = r.uniform(0, w), r.uniform(0, h), r.uniform(80, 300) * s
        horiz = r.random() < .7
        step = 10 * s
        for i in range(int(L / step)):
            if i % 2 == 0:
                if horiz:
                    d.line([(x + i * step, y), (x + i * step + step * .6, y)], fill=_a(CYAN, .35), width=max(1, int(s)))
                else:
                    d.line([(x, y + i * step), (x, y + i * step + step * .6)], fill=_a(CYAN, .35), width=max(1, int(s)))
    for _ in range(int(10 * A)):
        x, y, q = r.uniform(0, w), r.uniform(0, h), r.choice([6, 8, 10]) * s
        d.rectangle([x, y, x + q, y + q], fill=_a(CYAN, .55))

    # big faint ring segments
    for _ in range(int(3 * max(1, A))):
        cx, cy, R = r.uniform(.1, .9) * w, r.uniform(.15, .85) * h, r.uniform(120, 340) * s
        for k in range(r.randint(2, 4)):
            rr, a0 = R * (1 - k * .12), r.uniform(0, 360)
            d.arc([cx - rr, cy - rr, cx + rr, cy + rr], a0, a0 + r.uniform(60, 220), fill=_a(CYAN, r.uniform(.12, .3)),
                  width=max(1, int(r.choice([1, 2, 4]) * s)))

    glow = lines.filter(ImageFilter.GaussianBlur(6 * s))
    glow2 = lines.filter(ImageFilter.GaussianBlur(16 * s))
    out = Image.alpha_composite(bg, glow2)
    out = Image.alpha_composite(out, glow)
    out = Image.alpha_composite(out, lines)

    # light particles: soft bokeh plus sharp specks
    bok = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bok)
    for _ in range(int(160 * A)):
        x, y, R = r.uniform(0, w), r.uniform(0, h), r.choice([1, 1, 1.5, 2, 3, 5]) * s
        c = r.choice([CYAN, CYAN, (120, 230, 255), (60, 200, 120)])
        bd.ellipse([x - R, y - R, x + R, y + R], fill=_a(c, r.uniform(.3, .9)))
    out = Image.alpha_composite(out, bok.filter(ImageFilter.GaussianBlur(2 * s)))
    out = Image.alpha_composite(out, bok.filter(ImageFilter.GaussianBlur(.6 * s)))
    return out.convert("RGB")


def make(w: int, h: int, seed="hud", scale: float = 1.0, style: str = "circuit") -> Image.Image:
    """An RGB background of size w x h. scale = device pixel ratio (2 on Retina).
    style: "circuit" (traces + particles) or "panels" (dense mini-panels)."""
    if style == "circuit":
        return make_circuit(w, h, seed, scale)
    bg = Image.new("RGB", (w, h))
    gd = ImageDraw.Draw(bg)
    for y in range(h):
        t = y / max(1, h - 1)
        gd.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOT)))
    # faint grid
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(grid)
    step = int(40 * scale)
    for x in range(0, w, step):
        g.line([(x, 0), (x, h)], fill=_a(CYAN, .05))
    for y in range(0, h, step):
        g.line([(0, y), (w, y)], fill=_a(CYAN, .05))
    bg = Image.alpha_composite(bg.convert("RGBA"), grid)

    p = Painter(w, h, seed, scale)
    p.frames()
    p.fill()
    lines = p.img
    glow = lines.filter(ImageFilter.GaussianBlur(5 * scale))
    out = Image.alpha_composite(bg, glow)
    out = Image.alpha_composite(out, lines)
    return out.convert("RGB")


if __name__ == "__main__":
    import sys
    make(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "hud").save("busy_preview.png")
