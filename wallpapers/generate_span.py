"""One continuous HUD spanning MacBook | portrait | ultrawide, cropped per display."""
import io, math, random, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFilter, ImageChops
from hud_art import THEMES, font, panel, hex_grid
from playwright.sync_api import sync_playwright

RINGS_HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_rings.html")


def render_rings(color, jobs):
    """Draw the Jarvis HUD core/gauges with the same canvas code as hud/big.html; returns RGBA images."""
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 2400, "height": 2400})
        pg.goto("file://" + RINGS_HTML)
        pg.wait_for_load_state("networkidle")
        pg.evaluate('Promise.all([document.fonts.load("700 40px Rajdhani"), document.fonts.load("600 40px Rajdhani")])')
        pg.evaluate(f"color = {list(color)}")
        for name, js in jobs.items():
            pg.evaluate(js)
            png = pg.locator("#c").screenshot(omit_background=True)
            out[name] = Image.open(io.BytesIO(png)).convert("RGBA")
        b.close()
    return out


def add_glow(base, ring, cx, cy, size):
    """Additively blend an RGBA ring image centered at (cx, cy) on an RGB canvas."""
    ring = ring.resize((int(size), int(size)), Image.LANCZOS)
    a = ring.getchannel("A")
    rgb = ImageChops.multiply(ring.convert("RGB"), Image.merge("RGB", (a, a, a)))
    x0, y0 = int(cx - size / 2), int(cy - size / 2)
    region = base.crop((x0, y0, x0 + rgb.width, y0 + rgb.height))
    base.paste(ImageChops.add(region, rgb), (x0, y0))

K = 2  # canvas pixels per point
OUT = os.path.expanduser("~/Pictures/HUD-Wallpapers/span")
# Cocoa frames (points, y-up) from NSScreen
SCREENS = {
    "macbook":  dict(x=-2790, y=-115, w=1710, h=1107, px=(3420, 2214)),
    "portrait": dict(x=-1080, y=-398, w=1080, h=1920, px=(1080, 1920)),
    "ultrawide": dict(x=0, y=0, w=3840, h=1080, px=(3840, 1080)),
}
X0 = min(s["x"] for s in SCREENS.values())
TOP = max(s["y"] + s["h"] for s in SCREENS.values())
CW = max(s["x"] + s["w"] for s in SCREENS.values()) - X0
CH = TOP - min(s["y"] for s in SCREENS.values())
for s in SCREENS.values():  # canvas rect in points (y-down)
    s["cx"], s["cy"] = s["x"] - X0, TOP - (s["y"] + s["h"])

def P(v): return v * K

def render(tname, th, seed):
    rng = random.Random(seed)
    W, H = P(CW), P(CH)
    u = K
    g, hi, acc = th["glow"], th["hi"], th["acc"]
    U = SCREENS["ultrawide"]; M = SCREENS["macbook"]; T = SCREENS["portrait"]
    hy = P(U["cy"] + U["h"] / 2)  # shared horizon line (ultrawide center height)

    # background: dark base + soft glow pools behind each screen's focal point
    small = Image.new("RGB", (W // 32, H // 32), th["bg"])
    sd = ImageDraw.Draw(small)
    foci = [(P(U["cx"] + U["w"] / 2), hy, P(900)), (P(T["cx"] + T["w"] / 2), P(T["cy"] + 400), P(650)),
            (P(M["cx"] + 520), hy, P(700))]
    for fx, fy, fr in foci:
        for r in range(int(fr / 32), 0, -1):
            k = (1 - r / (fr / 32)) ** 2 * .2
            col = tuple(int(th["bg"][i] + (g[i] - th["bg"][i]) * k) for i in range(3))
            sd.ellipse([fx / 32 - r, fy / 32 - r, fx / 32 + r, fy / 32 + r], fill=col)
    img = small.resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(20))

    lay = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(lay)
    hex_grid(d, W, H, 26 * u, tuple(int(c * .12) for c in g))

    # ---- shared horizon track across all screens ----
    d.line([0, hy, W, hy], fill=tuple(int(c * .55) for c in g), width=u)
    x = 0
    while x < W:
        d.line([x, hy - 6 * u, x, hy + 6 * u], fill=g, width=u)
        x += 60 * u
    for _ in range(14):  # bright data packets travelling the line
        px_ = rng.uniform(0, W)
        d.line([px_, hy, px_ + rng.uniform(40, 160) * u, hy], fill=hi, width=3 * u)

    # ---- ULTRAWIDE: arc reactor + panels + radars ----
    ux, uw, uh = P(U["cx"]), P(U["w"]), P(U["h"])
    cx, cy, R = ux + uw / 2, hy, uh * .42
    stamps = [("core", cx, cy, uh * .96)]
    pw, ph = min(uw * .2, R * 1.3), R * .62
    titles = ["SUIT INTEGRITY", "FLIGHT TELEMETRY", "POWER OUTPUT", "TARGET ANALYSIS", "ENV SCAN", "COMMS",
              "THREAT MATRIX", "NAV SYSTEMS", "REPULSOR STATUS", "BIOMETRICS"]
    rng.shuffle(titles); ti = iter(titles)
    for px_, py_ in [(cx - R * 1.35 - pw, cy - ph - 10 * u), (cx - R * 1.35 - pw, cy + 10 * u),
                     (cx + R * 1.35, cy - ph - 10 * u), (cx + R * 1.35, cy + 10 * u)]:
        panel(d, px_, py_, pw, ph, th, rng, u, next(ti))
    stamps += [("systems", ux + uw * .075, cy, uh * .4), ("power", ux + uw * .925, cy, uh * .4)]

    # ---- PORTRAIT: radar scope on top, stacked panels ----
    tx, tw, tt = P(T["cx"]), P(T["w"]), P(T["cy"])
    rc_y = tt + P(420)
    stamps.append(("uplink", tx + tw / 2, rc_y, P(640)))
    pw2, ph2 = tw * .84, P(220)
    for py_ in (hy - P(30) - ph2, hy + P(30), hy + P(30) + ph2 + P(30)):
        panel(d, tx + tw * .08, py_, pw2, ph2, th, rng, u, next(ti))

    # ---- MACBOOK: targeting reticle + panels ----
    mx, mw, mt, mh = P(M["cx"]), P(M["w"]), P(M["cy"]), P(M["h"])
    stamps.append(("shield", mx + mw * .3, hy, mh * .5))
    pw3, ph3 = mw * .36, mh * .24
    for py_ in (hy - P(20) - ph3, hy + P(20)):
        panel(d, mx + mw * .58, py_, pw3, ph3, th, rng, u, next(ti))

    # ---- per-screen corner brackets + text ----
    for s in SCREENS.values():
        x0, y0, x1, y1 = P(s["cx"]), P(s["cy"]), P(s["cx"] + s["w"]), P(s["cy"] + s["h"])
        m, L = 40 * u, 120 * u
        for (x, y, sx, sy) in [(x0 + m, y0 + m, 1, 1), (x1 - m, y0 + m, -1, 1), (x0 + m, y1 - m, 1, -1), (x1 - m, y1 - m, -1, -1)]:
            d.line([x, y, x + sx * L, y], fill=hi, width=2 * u)
            d.line([x, y, x, y + sy * L], fill=hi, width=2 * u)
    m = 40 * u
    d.text((mx + m + 20 * u, mt + m + 40 * u), "JARVIS // SYSTEMS ONLINE", fill=hi, font=font(26 * u))
    d.text((mx + m + 20 * u, mt + m + 78 * u), f"NODE {rng.randint(1000,9999)}-X  ·  3 DISPLAYS LINKED  ·  UPLINK SECURE", fill=g, font=font(16 * u))
    d.text((tx + m + 20 * u, tt + P(1920) - m - 60 * u), "SECTOR SWEEP  ·  RANGE 40 KM", fill=g, font=font(16 * u))
    ft = font(22 * u)
    lbl = "ALT 12,402 FT   HDG 274°   SPD MACH 0.84"
    bb = d.textbbox((0, 0), lbl, font=ft)
    d.text((ux + uw - m - 20 * u - (bb[2] - bb[0]), P(U["cy"]) + uh - m - 50 * u), lbl, fill=g, font=ft)

    # bloom + scanlines
    out = ImageChops.add(img, lay)
    out = ImageChops.add(out, lay.filter(ImageFilter.GaussianBlur(6 * u)))
    out = ImageChops.add(out, lay.filter(ImageFilter.GaussianBlur(22 * u)).point(lambda v: int(v * .8)))
    sl = Image.new("L", (1, H), 255)
    for yy in range(0, H, 4 * K):
        sl.putpixel((0, yy), 215)
    out = ImageChops.multiply(out, sl.resize((W, H)).convert("RGB"))

    rings = render_rings(g, {"core": "core(2400,true)",
                             "systems": "gauge(1000,72,1,'SYSTEMS','ONLINE')",
                             "power": "gauge(1000,88,-1,'ARC POWER','STABLE')",
                             "uplink": "gauge(1000,55,1,'UPLINK','SECURE')",
                             "shield": "gauge(1000,94,-1,'SHIELDS','NOMINAL')"})
    for name, x, y, size in stamps:
        add_glow(out, rings[name], x, y, size)

    os.makedirs(OUT, exist_ok=True)
    out.resize((W // 6, H // 6), Image.LANCZOS).save(os.path.join(OUT, f"preview_{tname}.png"))
    for name, s in SCREENS.items():
        crop = out.crop((P(s["cx"]), P(s["cy"]), P(s["cx"] + s["w"]), P(s["cy"] + s["h"])))
        if crop.size != s["px"]:
            crop = crop.resize(s["px"], Image.LANCZOS)
        p = os.path.join(OUT, f"span_{tname}_{name}.png")
        crop.save(p)
        print(p)

if __name__ == "__main__":
    for i, (tname, th) in enumerate(THEMES.items()):
        render(tname, th, 100 + i)
