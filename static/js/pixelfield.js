// Pixel-grid hero background: load reveal, looping ripples, cursor light.
// Ported to plain JS from the 21st.dev "Payments Hero Section" (FluxPay) PixelField component.
const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
const smoothstep = (e0, e1, x) => { const t = clamp((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t); };
const easeOutCubic = (t) => 1 - (1 - t) ** 3;
const noise = (cell, ring) => { const s = Math.sin(cell * 12.9898 + ring * 78.233) * 43758.5453; return s - Math.floor(s); };
const mix = (a, b, t) => [0, 1, 2, 3].map((k) => a[k] + (b[k] - a[k]) * t);
const css = ([r, g, b, a]) => `rgba(${r | 0},${g | 0},${b | 0},${a.toFixed(3)})`;
const MID = 0.5, ZONES = 6, STEPS = 32, FILLS = ZONES * 2 * STEPS, HIDDEN = 0xffff, BAND = 70;

const F = { columns: 74, minCell: 14, maxCell: 24, restSize: 0.26, reveal: 1.5, revealX: 50, revealY: 48 };
const R = { strength: 0.85, whiteShare: 0.24, every: 3, travel: 6.2, width: 48, push: 3 };
const C = { radius: 170, glow: 1, pulse: 3.2, grow: 2.4, follow: 0.16 };
const G = { strength: 0.8, width: 105, height: 60 };
const COL = { rest: [31, 74, 142, 0.6], lit: [101, 181, 255, 1], pale: [212, 236, 255, 0.6], crest: [79, 156, 240, 1], white: [240, 248, 255, 0.95] };

const stops = (g) => ({ rest: mix(COL.rest, COL.pale, g), lit: mix(COL.lit, COL.white, g * 0.8), crest: mix(COL.crest, COL.white, g * 0.7) });
const blueAt = (l, g) => { const s = stops(g); return css(l > MID ? mix(s.lit, s.crest, (l - MID) / (1 - MID)) : mix(s.rest, s.lit, l / MID)); };
const whiteAt = (l, g) => { const s = stops(g); return css(l > 0.3 ? mix(s.crest, COL.white, Math.min(1, (l - 0.3) / 0.4)) : mix(s.rest, s.crest, l / 0.3)); };
const glowAt = (x, y, w, h) => { const dx = (x - w / 2) / ((w * G.width) / 100), dy = (h - y) / ((h * G.height) / 100); return (1 - smoothstep(0, 0.8, Math.hypot(dx, dy))) * G.strength; };

export function pixelField(area, canvas) {
  const ctx = canvas.getContext("2d");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fills = Array.from({ length: ZONES * 2 }, (_, slot) => {
    const gl = Math.floor(slot / 2) / (ZONES - 1), ramp = slot % 2 ? whiteAt : blueAt;
    return Array.from({ length: STEPS }, (__, s) => ramp(s / (STEPS - 1), gl));
  }).flat();
  const counts = new Uint32Array(FILLS), starts = new Uint32Array(FILLS), rings = [];
  const p = { x: 0, y: 0, tx: 0, ty: 0, s: 0, t: 0 };
  let W = 0, H = 0, n = 0, reach = 1, size = 0, cx, cy, from, dx, dy, zone, phase, drawX, drawY, scale, fill, order;
  let started = -1, lastRing = -Infinity, ringCount = 0, raf = 0, onScreen = true;

  const layout = () => {
    W = area.clientWidth; H = area.clientHeight;
    const dpr = Math.min(devicePixelRatio || 1, 2), cell = clamp(W / F.columns, F.minCell, F.maxCell);
    const cols = Math.ceil(W / cell) + 1, rows = Math.ceil(H / cell) + 1;
    const ox = (W - (cols - 1) * cell) / 2, oy = (H - (rows - 1) * cell) / 2, rx = (W * F.revealX) / 100, ry = (H * F.revealY) / 100;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    reach = Math.hypot(Math.max(rx, W - rx), Math.max(ry, H - ry)); size = cell * F.restSize; n = cols * rows;
    cx = new Float32Array(n); cy = new Float32Array(n); from = new Float32Array(n); dx = new Float32Array(n); dy = new Float32Array(n);
    zone = new Uint8Array(n); phase = new Float32Array(n); drawX = new Float32Array(n); drawY = new Float32Array(n);
    scale = new Float32Array(n); fill = new Uint16Array(n); order = new Uint32Array(n);
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const i = r * cols + c, x = ox + c * cell, y = oy + r * cell, d = Math.hypot(x - rx, y - ry);
      cx[i] = x; cy[i] = y; from[i] = d; dx[i] = d ? (x - rx) / d : 0; dy[i] = d ? (y - ry) / d : 0;
      zone[i] = Math.round(clamp(glowAt(x, y, W, H), 0, 1) * (ZONES - 1)); phase[i] = noise(i, 0) * Math.PI * 2;
    }
  };

  const frame = (now) => {
    if (started < 0) started = now;
    const prog = reduce ? 1 : clamp((now - started) / (F.reveal * 1000), 0, 1), revealing = prog < 1;
    const front = revealing ? easeOutCubic(prog) * (reach + BAND * 3) : Infinity, speed = reach / (R.travel * 1000);
    if (!reduce && now - lastRing >= R.every * 1000) { rings.push({ born: now, id: ringCount++ }); lastRing = now; }
    while (rings.length && (now - rings[0].born) * speed > reach + R.width * 3) rings.shift();
    p.x += (p.tx - p.x) * C.follow; p.y += (p.ty - p.y) * C.follow; p.s += (p.t - p.s) * 0.08;
    const lit = p.s > 0.01, pt = (now / (C.pulse * 1000)) * Math.PI * 2;
    counts.fill(0);
    for (let i = 0; i < n; i++) {
      const d = from[i];
      if (d > front) { fill[i] = HIDDEN; continue; }
      let level = 0, shift = 0, strongest = 0, sid = -1, grow = 1;
      if (revealing) { const o = (d - front) / BAND; level += Math.exp(-o * o) * MID * (1 - prog); }
      for (const ring of rings) {
        const rad = (now - ring.born) * speed, o = (d - rad) / R.width;
        if (o > 3 || o < -3) continue;
        const band = Math.exp(-o * o) * Math.max(0, 1 - (rad / reach) ** 2);
        level += R.strength * band; shift += R.push * band;
        if (band > strongest) { strongest = band; sid = ring.id; }
      }
      if (lit) {
        const near = Math.hypot(cx[i] - p.x, cy[i] - p.y);
        if (near < C.radius) {
          const fo = (1 - near / C.radius) ** 2 * p.s;
          level += C.glow * MID * fo * (0.2 + 0.8 * (0.5 + 0.5 * Math.sin(pt + phase[i])));
          grow += (C.grow - 1) * fo;
        }
      }
      const spark = sid >= 0 && noise(i, sid) < R.whiteShare;
      const idx = (zone[i] * 2 + (spark ? 1 : 0)) * STEPS + Math.round(clamp(level, 0, 1) * (STEPS - 1));
      fill[i] = idx; counts[idx]++; drawX[i] = cx[i] + dx[i] * shift; drawY[i] = cy[i] + dy[i] * shift; scale[i] = grow;
    }
    let total = 0;
    for (let f = 0; f < FILLS; f++) { starts[f] = total; total += counts[f]; }
    for (let i = 0; i < n; i++) if (fill[i] !== HIDDEN) order[starts[fill[i]]++] = i;
    ctx.clearRect(0, 0, W, H);
    let k = 0;
    for (let f = 0; f < FILLS; f++) {
      const m = counts[f]; if (!m) continue;
      ctx.beginPath();
      for (const end = k + m; k < end; k++) { const i = order[k], s = size * scale[i]; ctx.rect(drawX[i] - s / 2, drawY[i] - s / 2, s, s); }
      ctx.fillStyle = fills[f]; ctx.fill();
    }
  };

  const loop = (now) => { frame(now); raf = requestAnimationFrame(loop); };
  const play = () => { if (reduce || raf || !onScreen || document.hidden) return; raf = requestAnimationFrame(loop); };
  const pause = () => { cancelAnimationFrame(raf); raf = 0; };
  const relayout = () => { layout(); if (reduce) frame(performance.now()); };
  const fine = matchMedia("(hover: hover) and (pointer: fine)");
  area.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse" || !fine.matches) return;
    const r = canvas.getBoundingClientRect(); p.tx = e.clientX - r.left; p.ty = e.clientY - r.top;
    if (p.s < 0.01) { p.x = p.tx; p.y = p.ty; } p.t = 1;
  });
  area.addEventListener("pointerleave", () => { p.t = 0; });
  document.addEventListener("visibilitychange", () => (document.hidden ? pause() : play()));
  new ResizeObserver(relayout).observe(area);
  new IntersectionObserver(([e]) => { onScreen = e.isIntersecting; onScreen ? play() : pause(); }).observe(canvas);
  relayout(); play();
}
