"""Turn the live Jarvis dashboard (hud/big.html, served by hud_state.py) into wallpapers for the 3 screens.

Needs Jarvis running (http://127.0.0.1:8765). Usage: python dashboard_wallpaper.py [--set] [--public]
  --set     make them your desktop pictures
  --public  draw the shareable version into wallpapers/dashboard/ (generic launchers, label, made-up
            weather and sample stats from personal_example.py; nothing from your personal.py)
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
PUBLIC = "--public" in sys.argv
if PUBLIC:
    import personal_example as _me
else:
    try:
        import personal as _me
    except ImportError:
        import personal_example as _me


URL = "http://127.0.0.1:8765/big"
OUT = os.path.join(HERE, "dashboard") if PUBLIC else os.path.expanduser("~/Pictures/HUD-Wallpapers/dashboard")
SCREENS = {  # name: (width, height, device scale)
    "ultrawide": (3840, 1080, 1),
    "portrait": (1080, 1920, 1),
    "macbook": (1710, 1107, 2),
}

# Fraction of a screen kept empty at the bottom for the live Jarvis window (it sits there on the portrait HP).
RESERVE_BOTTOM = {"portrait": 0.25}

# Dense HUD background (busy_layer.py) behind the dashboard. False = plain dark background.
BUSY = True
BUSY_STYLE = "circuit"   # "circuit" (glowing traces) or "panels" (dense mini-panels)

# .p elements in page order: 0 days, 1 hline, 2 date, 3 cpu, 4 ram, 5 storage, 6 power, 7 launch1, 8 launch2,
# 9 core, 10 dashboard label, 11 claude use, 12 clock, 13 conversation, 14 weather, 15 network, 16 minimize, 17 hint
LAYOUTS = {
    # wide stage: spread the groups across 3200 units
    "ultrawide": dict(stage=(3200, 900), pos={
        2: (240, 72), 3: (470, 96), 4: (330, 300), 5: (250, 510), 6: (270, 700),
        7: (980, 300), 8: (980, 640), 9: (1340, 150), 10: (1340, 700), 11: (1130, 72), 12: (1830, 72),
        13: (2080, 300), 15: (2080, 690), 14: (2760, 64)}, sizes={13: (360, 330), 15: (600, None)}),
    # tall stage: core in the middle, data stacked
    "portrait": dict(stage=(900, 1660), pos={
        2: (40, 80), 3: (270, 100), 12: (460, 80), 11: (680, 95),
        7: (30, 330), 8: (30, 590), 9: (300, 270), 10: (300, 790),
        4: (40, 860), 6: (250, 870), 5: (470, 870),
        13: (40, 1090), 15: (40, 1470), 14: (470, 1100)}, sizes={13: (390, 330), 15: (390, None), 14: (400, None)}),
    # far-left screen: the JARVIS core is the centrepiece
    "macbook": dict(stage=(1600, 1036), pos={9: (540, 258), 10: (540, 900), 2: (70, 110), 12: (1350, 110),
                    6: (90, 790), 3: (1360, 800)}, sizes={}, scale={9: 1.5},
                    hide=[4, 5, 7, 8, 11, 13, 14, 15]),
}

CLOCK = ("8:08", "PM")
DOW = _me.WALLPAPER_DAY_WORD  # word shown under the date instead of the weekday (None = real weekday)
DATE = "2026-08-08T20:08:00"  # fixed date shown on the wallpaper (None = today)
# fixed system stats shown on the wallpaper (anything left out = live value at render time)
STATS = {"cpu": 8, "battery": 78}
if PUBLIC:   # sample numbers instead of this Mac's
    STATS.update(ram=42, ram_used=6.7, ram_total=16.0, swap=0, disk=38, disk_free=312, disk_total=500,
                 uptime=3 * 86400 + 4 * 3600 + 20 * 60, up=120_000, down=2_400_000, procs=512, cores=10, plugged=True)  # fixed time shown on the clock gauge (None = time of the render)

LOG = list(_me.WALLPAPER_LOG)  # replaces the live conversation panel
HIDE_LAUNCHERS = list(getattr(_me, "WALLPAPER_HIDE_LAUNCHERS", []))


def _sample_weather() -> dict:
    """Made-up 7-day forecast for --public (no real location)."""
    import datetime as dt
    days = [(dt.date(2026, 8, 8) + dt.timedelta(days=i)).isoformat() for i in range(7)]
    return {"current": {"temperature_2m": 72, "apparent_temperature": 74, "relative_humidity_2m": 48,
                        "wind_speed_10m": 6, "weather_code": 1},
            "daily": {"time": days, "weather_code": [1, 0, 2, 3, 61, 1, 0],
                      "temperature_2m_max": [78, 81, 79, 74, 70, 76, 80], "temperature_2m_min": [63, 64, 62, 60, 58, 61, 63],
                      "precipitation_probability_max": [5, 0, 10, 20, 60, 10, 0],
                      "sunrise": [d + "T06:21" for d in days], "sunset": [d + "T19:58" for d in days]}}


def _public_page_js() -> str:
    """Swap the live dashboard's personal bits (launchers, label, city, project) for the template's."""
    import html
    rows = ["".join(f'<a onclick="go(\'{k}\')">{html.escape(l)}</a>' for k, l, _ in row) for row in _me.LAUNCHERS]
    return ("(a) => { const L = document.querySelectorAll('.launch'); L[0].innerHTML = a[0]; L[1].innerHTML = a[1];"
            " for (const el of document.querySelectorAll('.lbl')) {"
            "   if (el.textContent.includes('·') && el.textContent.toLowerCase().includes('systems')) el.textContent = a[2]; }"
            " const w = document.getElementById('w-temp').closest('.p').querySelector('.lbl'); w.textContent = a[3];"
            " const pr = document.getElementById('project'); pr.id = 'project-wall'; pr.textContent = 'project: projects';"
            " const d = document.createElement('div'); d.id = 'project'; d.hidden = true; document.body.append(d); }",
            [rows[0], rows[1], _me.DASH_LABEL, _me.WEATHER["city"]])


JS = """([sw, sh, pos, sizes, scale, hide, log, clock, BUSY, vh, hideLaunch]) => {
  if (clock) {  // freeze the clock: the page rewrites #time/#ampm, so hand it hidden stand-ins
    for (const [id, v] of [['time', clock[0]], ['ampm', clock[1]]]) {
      const el = document.getElementById(id); el.id = id + '-wall'; el.textContent = v;
      const dummy = document.createElement('div'); dummy.id = id; dummy.hidden = true; document.body.append(dummy);
    }
    const mins = parseInt(clock[0].split(':')[1]), og = gauge;
    gauge = (id, pct, ...rest) => og(id, id === 'r-clock' ? mins * 60 / 36 : pct, ...rest);
  }
  const conv = document.getElementById('conv');
  conv.id = 'conv-wall';  // the page keeps refreshing #conv; give it a hidden stand-in instead
  const dummy = document.createElement('div'); dummy.id = 'conv'; dummy.hidden = true; document.body.append(dummy);
  conv.parentElement.querySelector('.lbl').textContent = 'System Log';
  for (const name of (hideLaunch || [])) document.querySelector(`.launch a[onclick="go('${name}')"]`)?.remove();
  conv.innerHTML = '';
  for (const [who, text] of log) {
    const d = document.createElement('div'); d.className = 'row' + (who === 'JARVIS' ? '' : ' you');
    const b = document.createElement('b'); b.textContent = who; d.append(b, document.createTextNode(text)); conv.append(d);
  }
  document.body.style.background = BUSY ? 'transparent' : '#00060c';
  if (BUSY) document.querySelector('.backdrop')?.remove();
  const st = document.getElementById('stage'), ps = st.querySelectorAll(':scope > .p');
  for (const i of [16, 17, ...hide]) ps[i].style.display = 'none';
  for (const [i, k] of Object.entries(scale)) ps[i].style.transform = `scale(${k})`;
  st.style.width = sw + 'px'; st.style.height = sh + 'px';
  for (const [i, [x, y]] of Object.entries(pos)) { ps[i].style.left = x + 'px'; ps[i].style.top = y + 'px'; }
  for (const [i, [w, h]] of Object.entries(sizes)) {
    ps[i].style.width = w + 'px'; if (h) ps[i].style.height = h + 'px';
    ps[i].querySelectorAll('canvas').forEach(c => c.style.width = w + 'px');
  }
  // vh: fraction of the screen height the dashboard may use (live wallpaper leaves room for Jarvis)
  const frac = vh || 1;
  window.fit = () => {}; removeEventListener('resize', fit);
  const place = () => {
    const H = innerHeight * frac - (frac < 1 ? 40 : 0);
    st.style.top = (H / 2) + 'px';
    const k = Math.min(innerWidth / sw, H / sh);
    st.style.transform = `scale(${k}) translate(${-sw / 2}px, ${-sh / 2}px)`;
  };
  place(); addEventListener('resize', place);
}"""


def render():
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    paths = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for name, (w, h, dpr) in SCREENS.items():
            keep = 1 - RESERVE_BOTTOM.get(name, 0)
            pg = b.new_page(viewport={"width": w, "height": round(h * keep)}, device_scale_factor=dpr)
            if STATS:  # rewrite the stats feed so the gauges show the fixed values
                def fix_sys(route):
                    try:   # Jarvis's tiny server sometimes resets one poll; skip it, the next one lands
                        r = route.fetch(); d = r.json(); d.update(STATS)
                        route.fulfill(response=r, json=d)
                    except Exception:
                        try:
                            route.abort()
                        except Exception:
                            pass
                pg.route("**/sys", fix_sys)
            if PUBLIC:
                pg.route("**/weather", lambda route: route.fulfill(json=_sample_weather()))
            if DATE:
                pg.clock.set_fixed_time(DATE)
            pg.goto(URL)
            if PUBLIC:
                js, args = _public_page_js()
                pg.evaluate(js, args)
            L = LAYOUTS[name]
            str_keys = lambda d: {str(k): v for k, v in d.items()}
            pg.evaluate(JS, [L["stage"][0], L["stage"][1], str_keys(L["pos"]), str_keys(L["sizes"]),
                             str_keys(L.get("scale", {})), L.get("hide", []), LOG, CLOCK, BUSY, None, HIDE_LAUNCHERS])
            if DOW:  # freeze the weekday label: the page rewrites #dow, so hand it a hidden stand-in
                pg.evaluate("""(t) => { const el = document.getElementById('dow'); el.id = 'dow-wall'; el.textContent = t;
                  const d = document.createElement('div'); d.id = 'dow'; d.hidden = true; document.body.append(d); }""", DOW)
            pg.wait_for_timeout(3500)  # let system stats, weather and the rings settle
            path = os.path.join(OUT, f"dash_{name}_{stamp}.png")
            pg.screenshot(path=path, omit_background=BUSY)
            from PIL import Image, ImageFilter
            dash = Image.open(path).convert("RGBA")
            if BUSY:  # busy art over the WHOLE screen (the strip under the see-through Jarvis too)
                from busy_layer import make
                full = make(w * dpr, h * dpr, seed=name, scale=dpr, style=BUSY_STYLE).convert("RGBA")
                m = dash.getchannel("A").point(lambda v: 255 if v > 40 else 0)
                m = m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(14 * dpr)).point(lambda v: int(v * .8))
                top = full.crop((0, 0, dash.width, dash.height))
                top = Image.composite(Image.new("RGBA", top.size, (0, 6, 12, 255)), top, m)
                full.paste(Image.alpha_composite(top, dash), (0, 0))
                full = full.convert("RGB")
            else:
                full = Image.new("RGB", (w * dpr, h * dpr), (0, 6, 12))
                full.paste(dash.convert("RGB"), (0, 0))  # reserved bottom strip stays plain
            full.save(path)
            paths[name] = path
            pg.unroute_all(behavior="ignoreErrors")
            pg.close()
        b.close()
    return paths, stamp


def prune(stamp):
    """macOS caches wallpapers by path, so each run writes new names; drop older renders once the new ones are set."""
    for f in os.listdir(OUT):
        if f.startswith("dash_") and stamp not in f:
            os.remove(os.path.join(OUT, f))


if __name__ == "__main__":
    paths, stamp = render()
    for k, v in paths.items():
        print(k, v)
    if "--set" in sys.argv and not PUBLIC:
        subprocess.run([os.path.join(HERE, "set_wallpapers.sh"), "--files",
                        paths["ultrawide"], paths["portrait"], paths["macbook"]], check=True)
        prune(stamp)
