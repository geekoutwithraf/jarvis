// Live wallpaper layer: circuit background + light pulses running along the traces + twinkling specks.
// Injected into /big by live_wallpaper.py. startLive("portrait") etc.
window.startLive = async function (name) {
  let meta = null;
  for (let i = 0; !meta; i++) {           // server can be slow right after a reboot: keep trying
    try { meta = await (await fetch(`/live/${name}.json`, { cache: "no-store" })).json(); }
    catch (e) { await new Promise((r) => setTimeout(r, Math.min(10000, 1000 * (i + 1)))); }
  }
  const bg = document.createElement("div");
  bg.id = "live-bg";
  bg.style.cssText = `position:fixed;inset:0;z-index:-2;background:#00060c url(/live/${name}.png?v=${meta.v}) 0 0 / 100% 100% no-repeat`;
  const cv = document.createElement("canvas");
  cv.style.cssText = "position:fixed;inset:0;z-index:-1;width:100vw;height:100vh;pointer-events:none";
  document.body.prepend(cv);
  document.body.prepend(bg);
  const img = new Image();                // only call it drawn once the circuit picture really loaded
  img.onload = () => { window.__liveOK = true; };
  img.src = `/live/${name}.png?v=${meta.v}`;
  const g = cv.getContext("2d");
  const dpr = Math.min(2, devicePixelRatio || 1);
  let sx = 1, sy = 1;
  function size() {
    cv.width = innerWidth * dpr; cv.height = innerHeight * dpr;
    sx = cv.width / meta.w; sy = cv.height / meta.h;
  }
  addEventListener("resize", size); size();

  // pre-measure every trace
  const traces = meta.traces.map((t) => {
    const p = t.p, seg = [];
    let L = 0;
    for (let i = 1; i < p.length; i++) {
      const l = Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]);
      seg.push(l); L += l;
    }
    return { p, seg, L, w: t.w };
  }).filter((t) => t.L > 40);

  function at(t, d) {  // point at distance d along trace t
    for (let i = 0; i < t.seg.length; i++) {
      if (d <= t.seg[i]) {
        const k = d / t.seg[i], a = t.p[i], b = t.p[i + 1];
        return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k];
      }
      d -= t.seg[i];
    }
    return t.p[t.p.length - 1];
  }
  const rnd = (a, b) => a + Math.random() * (b - a);
  const pulses = [];
  const S = meta.s || 1;                    // device pixel ratio the art was drawn at
  const area = (meta.w / S) * (meta.h / S) / (1920 * 1080);
  const N = Math.max(4, Math.round(12 * area));
  function spawn(p, now) {
    p.t = traces[(Math.random() * traces.length) | 0];
    p.d = 0; p.v = rnd(140, 380) * S; p.start = now + rnd(0, 2500);
    p.dir = Math.random() < 0.5 ? 1 : -1;
  }
  for (let i = 0; i < N; i++) { const p = {}; spawn(p, performance.now()); pulses.push(p); }

  const specks = Array.from({ length: Math.round(60 * area) }, () => ({
    x: Math.random() * meta.w, y: Math.random() * meta.h, r: rnd(0.6, 2) * S,
    ph: Math.random() * 6.28, sp: rnd(0.6, 2.2), g: Math.random() < 0.15,
  }));

  let last = 0, prev = performance.now();
  function frame(now) {
    requestAnimationFrame(frame);
    
    const dt = (now - prev) / 1000; prev = now; last = now;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, cv.width, cv.height);
    g.setTransform(sx, 0, 0, sy, 0, 0);
    g.globalCompositeOperation = "lighter";

    for (const s of specks) {               // twinkle
      const a = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(now / 1000 * s.sp + s.ph));
      g.fillStyle = s.g ? `rgba(80,220,140,${a})` : `rgba(90,220,255,${a})`;
      g.beginPath(); g.arc(s.x, s.y, s.r, 0, 6.283); g.fill();
    }
    for (const p of pulses) {               // light pulses running along the circuit
      if (now < p.start) continue;
      p.d += p.v * dt;
      if (p.d > p.t.L) { spawn(p, now); continue; }
      const d = p.dir > 0 ? p.d : p.t.L - p.d;
      const fade = Math.min(1, p.d / 60, (p.t.L - p.d) / 60);
      const tail = 60 * S;
      for (let k = 6; k >= 0; k--) {
        const q = at(p.t, Math.max(0, Math.min(p.t.L, d - p.dir * tail * k / 6)));
        const a = fade * (1 - k / 7) * 0.5;
        g.fillStyle = `rgba(0,214,255,${a})`;
        g.beginPath(); g.arc(q[0], q[1], (1 + p.t.w * 0.6) * (1 - k / 9), 0, 6.283); g.fill();
      }
      const h = at(p.t, d);
      const R = (2 + p.t.w) * 1.1;
      const grd = g.createRadialGradient(h[0], h[1], 0, h[0], h[1], R * 2.5);
      grd.addColorStop(0, `rgba(230,252,255,${fade})`);
      grd.addColorStop(0.25, `rgba(0,214,255,${0.8 * fade})`);
      grd.addColorStop(1, "rgba(0,214,255,0)");
      g.fillStyle = grd;
      g.beginPath(); g.arc(h[0], h[1], R * 2.5, 0, 6.283); g.fill();
    }
    g.globalCompositeOperation = "source-over";
  }
  requestAnimationFrame(frame);
};
