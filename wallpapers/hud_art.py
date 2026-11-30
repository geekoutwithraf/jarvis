"""Generate original holographic HUD wallpapers (Iron Man helmet-display style)."""
import math, random, os, sys
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageFont

OUT = os.path.expanduser("~/Pictures/HUD-Wallpapers")
SS = 2  # supersample factor

SCREENS = {
    "ultrawide_3840x1080": (3840, 1080),
    "macbook_2880x1864": (2880, 1864),
    "portrait_1080x1920": (1080, 1920),
}

THEMES = {
    "arc-cyan": dict(bg=(2, 8, 16), glow=(0, 190, 255), hi=(170, 240, 255), acc=(255, 140, 40)),
    "mark-gold": dict(bg=(12, 4, 4), glow=(255, 170, 40), hi=(255, 230, 170), acc=(255, 50, 40)),
    "stealth-red": dict(bg=(10, 2, 4), glow=(255, 45, 60), hi=(255, 190, 190), acc=(0, 200, 255)),
}

def font(px):
    for p in ["/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/SFNSMono.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, px)
    return ImageFont.load_default()

def background(W, H, bg, glow, cx, cy):
    small = Image.new("RGB", (W // 16, H // 16), bg)
    d = ImageDraw.Draw(small)
    sw, sh = small.size
    rmax = int(math.hypot(sw, sh) * 0.6)
    for r in range(rmax, 0, -1):
        t = 1 - r / rmax
        k = t ** 2.2 * 0.22
        col = tuple(int(bg[i] + (glow[i] - bg[i]) * k) for i in range(3))
        d.ellipse([cx / 16 - r, cy / 16 - r, cx / 16 + r, cy / 16 + r], fill=col)
    return small.resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(8))

def arc_ring(d, cx, cy, r, w, col, segs, gap, start=0):
    span = 360 / segs
    for i in range(segs):
        a0 = start + i * span
        d.arc([cx - r, cy - r, cx + r, cy + r], a0, a0 + span - gap, fill=col, width=w)

def ticks(d, cx, cy, r, n, ln, w, col, major=0):
    for i in range(n):
        a = 2 * math.pi * i / n
        L = ln * (2 if major and i % major == 0 else 1)
        x0, y0 = cx + r * math.cos(a), cy + r * math.sin(a)
        x1, y1 = cx + (r - L) * math.cos(a), cy + (r - L) * math.sin(a)
        d.line([x0, y0, x1, y1], fill=col, width=w)

def reactor(d, cx, cy, R, th, rng, u):
    g, hi, acc = th["glow"], th["hi"], th["acc"]
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=g, width=max(1, int(1.5 * u)))
    ticks(d, cx, cy, R * 0.97, 180, R * 0.025, max(1, int(u)), g, major=15)
    arc_ring(d, cx, cy, R * 0.88, int(R * 0.03), g, 3, 18, start=rng.uniform(0, 360))
    arc_ring(d, cx, cy, R * 0.82, int(R * 0.008) + 1, hi, 24, 4, start=rng.uniform(0, 360))
    d.arc([cx - R * .76, cy - R * .76, cx + R * .76, cy + R * .76], 200, 310, fill=acc, width=int(R * .02))
    arc_ring(d, cx, cy, R * 0.68, int(R * 0.06), g, 10, 6, start=rng.uniform(0, 36))
    ticks(d, cx, cy, R * 0.6, 72, R * 0.03, max(1, int(u)), hi)
    d.ellipse([cx - R * .5, cy - R * .5, cx + R * .5, cy + R * .5], outline=g, width=max(1, int(2 * u)))
    arc_ring(d, cx, cy, R * 0.42, int(R * 0.025), hi, 6, 20, start=rng.uniform(0, 60))
    for i in range(10):  # trapezoid "coil" blocks
        a = 2 * math.pi * i / 10
        pts = []
        for rr, da in [(0.36, -0.22), (0.36, 0.22), (0.24, 0.16), (0.24, -0.16)]:
            pts.append((cx + R * rr * math.cos(a + da), cy + R * rr * math.sin(a + da)))
        d.polygon(pts, outline=g, width=max(1, int(1.5 * u)))
    d.ellipse([cx - R * .17, cy - R * .17, cx + R * .17, cy + R * .17], outline=hi, width=int(R * .02))
    d.ellipse([cx - R * .1, cy - R * .1, cx + R * .1, cy + R * .1], fill=hi)
    # crosshair lines extending out
    for a in (0, 90, 180, 270):
        ra = math.radians(a)
        d.line([cx + R * 1.03 * math.cos(ra), cy + R * 1.03 * math.sin(ra),
                cx + R * 1.18 * math.cos(ra), cy + R * 1.18 * math.sin(ra)], fill=hi, width=max(1, int(2 * u)))

def mini_radar(d, cx, cy, r, th, rng, u):
    g, hi = th["glow"], th["hi"]
    for k in (1, .66, .33):
        d.ellipse([cx - r * k, cy - r * k, cx + r * k, cy + r * k], outline=g, width=max(1, int(u)))
    d.line([cx - r, cy, cx + r, cy], fill=g, width=max(1, int(u)))
    d.line([cx, cy - r, cx, cy + r], fill=g, width=max(1, int(u)))
    a = rng.uniform(0, 360)
    d.pieslice([cx - r, cy - r, cx + r, cy + r], a, a + 35, fill=tuple(int(c * .35) for c in g))
    for _ in range(5):
        aa, rr = rng.uniform(0, 2 * math.pi), rng.uniform(.15, .9) * r
        x, y = cx + rr * math.cos(aa), cy + rr * math.sin(aa)
        s = 3 * u
        d.ellipse([x - s, y - s, x + s, y + s], fill=th["acc"])

def panel(d, x, y, w, h, th, rng, u, title):
    g, hi, acc = th["glow"], th["hi"], th["acc"]
    c = min(w, h) * .08
    pts = [(x + c, y), (x + w, y), (x + w, y + h - c), (x + w - c, y + h), (x, y + h), (x, y + c)]
    d.polygon(pts, outline=g, width=max(1, int(1.5 * u)))
    f = font(int(h * .07))
    d.text((x + c + 6 * u, y + h * .05), title, fill=hi, font=f)
    d.line([x + c, y + h * .16, x + w - c, y + h * .16], fill=g, width=max(1, int(u)))
    kind = rng.choice(["bars", "wave", "list"])
    top, bot = y + h * .22, y + h * .9
    if kind == "bars":
        n = 14
        bw = (w * .8) / n
        for i in range(n):
            v = rng.uniform(.15, 1)
            bx = x + w * .1 + i * bw
            d.rectangle([bx, bot - (bot - top) * v, bx + bw * .6, bot], fill=acc if v > .85 else g)
    elif kind == "wave":
        pts = []
        ph, fr = rng.uniform(0, 6), rng.uniform(2, 5)
        for i in range(120):
            t = i / 119
            v = math.sin(t * fr * math.pi * 2 + ph) * .35 + math.sin(t * 23 + ph) * .1
            pts.append((x + w * .08 + t * w * .84, (top + bot) / 2 + v * (bot - top)))
        d.line(pts, fill=hi, width=max(1, int(1.5 * u)))
        d.line([x + w * .08, (top + bot) / 2, x + w * .92, (top + bot) / 2], fill=g, width=max(1, int(u)))
    else:
        labels = ["PWR", "THRUST", "HULL", "O2", "TEMP", "LINK", "CORE", "SYNC"]
        rng.shuffle(labels)
        fs = font(int(h * .065))
        rows = 5
        for i in range(rows):
            ly = top + i * (bot - top) / rows
            v = rng.uniform(.3, 1)
            d.text((x + w * .08, ly), labels[i], fill=g, font=fs)
            d.text((x + w * .72, ly), f"{v*100:5.1f}%", fill=hi, font=fs)
            bx0 = x + w * .32
            d.rectangle([bx0, ly + h * .02, bx0 + w * .36 * v, ly + h * .055], fill=acc if v < .45 else g)

def hex_grid(d, W, H, s, col):
    h = s * math.sqrt(3)
    for row in range(int(H / h) + 2):
        for colm in range(int(W / (1.5 * s)) + 2):
            cx = colm * 1.5 * s
            cy = row * h + (h / 2 if colm % 2 else 0)
            pts = [(cx + s * math.cos(math.pi / 3 * k), cy + s * math.sin(math.pi / 3 * k)) for k in range(6)]
            d.polygon(pts, outline=col)

def make(name, size, tname, th, seed):
    rng = random.Random(seed)
    W, H = size[0] * SS, size[1] * SS
    u = SS * max(1, min(size) / 1080)
    wide = W / H > 1.2
    cx, cy = W / 2, (H / 2 if wide or W / H > .8 else H * .36)
    R = min(W, H) * ((.36 if W / H > 2.5 else .28) if wide else .4)

    img = background(W, H, th["bg"], th["glow"], cx, cy)
    # line layer (glowing)
    lay = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(lay)
    hex_grid(d, W, H, 26 * u, tuple(int(c * .12) for c in th["glow"]))
    reactor(d, cx, cy, R, th, rng, u)

    if wide:
        pw, ph = min(W * .2, R * 1.3), R * .62
        side = [(cx - R * 1.35 - pw, cy - ph - 10 * u), (cx - R * 1.35 - pw, cy + 10 * u),
                (cx + R * 1.35, cy - ph - 10 * u), (cx + R * 1.35, cy + 10 * u)]
        if W / H > 2.5:  # ultrawide: extra radars on far edges
            mini_radar(d, W * .07, cy, R * .45, th, rng, u)
            mini_radar(d, W * .93, cy, R * .45, th, rng, u)
        else:
            mini_radar(d, cx - R * 1.35 - pw / 2, cy - ph * 1.6, R * .3, th, rng, u)
            mini_radar(d, cx + R * 1.35 + pw / 2, cy + ph * 1.6, R * .3, th, rng, u)
    else:
        pw, ph = W * .4, H * .1
        y0 = cy + R * 1.3
        side = [(W * .07, y0), (W * .53, y0), (W * .07, y0 + ph * 1.2), (W * .53, y0 + ph * 1.2)]
    titles = ["SUIT INTEGRITY", "FLIGHT TELEMETRY", "POWER OUTPUT", "TARGET ANALYSIS", "ENV SCAN", "COMMS"]
    rng.shuffle(titles)
    for (px, py), t in zip(side, titles):
        if px > 0 and px + pw < W:
            panel(d, px, py, pw, ph, th, rng, u, t)

    # corner brackets
    m, L = 40 * u, 120 * u
    for (x, y, sx, sy) in [(m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)]:
        d.line([x, y, x + sx * L, y], fill=th["hi"], width=int(2 * u))
        d.line([x, y, x, y + sy * L], fill=th["hi"], width=int(2 * u))
    ft = font(int(22 * u))
    d.text((m + 20 * u, m + 20 * u), "JARVIS // SYSTEMS ONLINE", fill=th["hi"], font=ft)
    d.text((m + 20 * u, m + 52 * u), f"NODE {rng.randint(1000,9999)}-{rng.choice('ABCDEFX')}  ·  UPLINK SECURE", fill=th["glow"], font=font(int(16 * u)))
    lbl = "ALT 12,402 FT   HDG 274°   SPD MACH 0.84"
    bb = d.textbbox((0, 0), lbl, font=ft)
    d.text((W - m - 20 * u - (bb[2] - bb[0]), H - m - 50 * u), lbl, fill=th["glow"], font=ft)

    # bloom
    glow1 = lay.filter(ImageFilter.GaussianBlur(6 * u))
    glow2 = lay.filter(ImageFilter.GaussianBlur(22 * u))
    out = ImageChops.add(img, lay)
    out = ImageChops.add(out, glow1)
    out = ImageChops.add(out, glow2.point(lambda v: int(v * .8)))
    # scanlines
    sl = Image.new("L", (1, H), 255)
    for yy in range(0, H, int(4 * SS)):
        sl.putpixel((0, yy), 215)
    out = ImageChops.multiply(out, sl.resize((W, H)).convert("RGB"))
    out = out.resize(size, Image.LANCZOS)
    path = os.path.join(OUT, f"hud_{tname}_{name}.png")
    out.save(path, optimize=True)
    print(path)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    s = 7
    for tname, th in THEMES.items():
        for name, size in SCREENS.items():
            s += 1
            make(name, size, tname, th, s)
