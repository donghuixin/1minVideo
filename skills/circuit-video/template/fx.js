/* fx.js —— 发光动效工具箱 + 时间线。
 * 约定：设计画布固定 1920×1080；所有绘制都是 t 的纯函数（不用 Math.random、不存跨帧状态），
 * 这样同一套代码既能跟着滚动条走，也能被录制脚本逐帧截图，还能随配音重新对时。 */
(function (root) {
  const W = 1920, H = 1080;
  let G = null;                                   // 当前绘制上下文；转场时会临时换成离屏画布
  const SERIF = '"Noto Serif SC","Noto Serif CJK SC","Songti SC",serif';
  const SANS = '"Noto Sans SC","Noto Sans CJK SC","PingFang SC",sans-serif';
  const COLOR = { bg: '#0b0a09', ink: '#efe6d6', gold: '#e8b86a', warm: '#ffb070', ice: '#8fc8ff' };

  // ---------- 基础 ----------
  function rng(seed) {                            // 可复现的伪随机：同一个 seed 永远给同一串数
    let a = seed >>> 0;
    return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const mix = (a, b, k) => a + (b - a) * k;
  const seg = (t, a, b) => clamp((t - a) / (b - a), 0, 1);       // t 在 [a,b] 内的进度 0..1
  const ease = (x) => { x = clamp(x, 0, 1); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
  const canvas = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
  const rgba = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };
  const loadImage = (src) => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.onerror = () => r(null); i.src = src; });

  // ---------- 文字 ----------
  function text(s, x, y, o = {}) {
    G.save();
    G.font = `${o.weight || 700} ${o.size || 48}px ${o.font || SERIF}`;
    G.textAlign = o.align || 'center'; G.textBaseline = 'middle'; G.globalAlpha *= (o.alpha ?? 1);
    if (o.glow) { G.shadowColor = o.glow; G.shadowBlur = o.blur || 30; }
    G.fillStyle = o.color || COLOR.ink; G.fillText(s, x, y); G.restore();
  }
  function measure(s, o = {}) { G.save(); G.font = `${o.weight || 700} ${o.size || 48}px ${o.font || SERIF}`; const w = G.measureText(s).width; G.restore(); return w; }
  // 浮现：上浮 + 去模糊。t0 开始，o.out 时刻淡出
  function rise(s, x, y, t0, t, o = {}) {
    const k = seg(t, t0, t0 + (o.dur || 0.5)); if (k <= 0) return;
    const out = o.out != null ? 1 - seg(t, o.out, o.out + 0.35) : 1;
    G.save(); G.filter = k < 1 ? `blur(${(1 - k) * 8}px)` : 'none';
    text(s, x, y + (1 - ease(k)) * 18, Object.assign({}, o, { alpha: ease(k) * out * (o.alpha ?? 1) })); G.restore();
  }
  // 打字机：k 为 0..1 的进度；lines 为多行；hi = [行号, 起始字, 颜色] 可把结尾几个字点亮
  function typewriter(lines, x, y, k, o = {}) {
    const total = lines.join('').length, typed = Math.floor(clamp(k, 0, 1) * total), lh = o.lineHeight || (o.size || 60) * 1.6;
    let used = 0, cursor = null;
    lines.forEach((ln, i) => {
      const n = clamp(typed - used, 0, ln.length); used += ln.length; if (n <= 0) return;
      const yy = y + i * lh, shown = ln.slice(0, n);
      if (o.hi && o.hi[0] === i && n > o.hi[1]) {
        const a = ln.slice(0, o.hi[1]), b = ln.slice(o.hi[1], n);
        text(a, x, yy, Object.assign({}, o, { align: 'left' }));
        text(b, x + measure(a, o), yy, Object.assign({}, o, { align: 'left', color: o.hi[2] || COLOR.gold, glow: rgba(o.hi[2] || COLOR.gold, 0.7) }));
      } else text(shown, x, yy, Object.assign({}, o, { align: 'left' }));
      if (n < ln.length || i === lines.length - 1) cursor = [x + measure(shown, o), yy];
    });
    if (cursor && typed < total && o.blink !== false) { G.fillStyle = o.cursor || COLOR.gold; G.fillRect(cursor[0] + 6, cursor[1] - (o.size || 60) / 2, 4, o.size || 60); }
  }
  // 故障字：amt 0..1，条带错位 + 红蓝分色
  function glitch(s, x, y, t, amt, o = {}) {
    const c = canvas(W, 300), g = c.getContext('2d');
    g.font = `${o.weight || 900} ${o.size || 140}px ${o.font || SANS}`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillStyle = o.color || '#fff'; g.fillText(s, W / 2, 150);
    const r = rng(Math.floor(t * 24) + 9);
    G.save(); G.globalAlpha *= (o.alpha ?? 1);
    if (o.glow) { G.shadowColor = o.glow; G.shadowBlur = 40; }
    for (let yy = 0; yy < 300; yy += 12) { const dx = r() < amt ? (r() - 0.5) * 80 * amt : 0; G.drawImage(c, 0, yy, W, 12, x - W / 2 + dx, y - 150 + yy, W, 12); }
    if (amt > 0.05) {
      G.globalCompositeOperation = 'lighter'; G.globalAlpha = 0.5 * amt; G.shadowBlur = 0;
      [['#ff2050', -8], ['#20c0ff', 8]].forEach(([col, dx]) => { const d = canvas(W, 300), q = d.getContext('2d'); q.drawImage(c, 0, 0); q.globalCompositeOperation = 'source-in'; q.fillStyle = col; q.fillRect(0, 0, W, 300); G.drawImage(d, x - W / 2 + dx * amt, y - 150); });
    }
    G.restore();
  }

  // ---------- 光 ----------
  function glowDot(x, y, r, color, a = 1) {       // 柔和光斑，color 用 #rrggbb
    const gr = G.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, rgba(color, a)); gr.addColorStop(1, rgba(color, 0));
    G.fillStyle = gr; G.beginPath(); G.arc(x, y, r, 0, 7); G.fill();
  }
  function bg(c1 = '#12100d', c2 = '#000') {
    const gr = G.createRadialGradient(W / 2, H * 0.45, 0, W / 2, H * 0.45, W * 0.75);
    gr.addColorStop(0, c1); gr.addColorStop(1, c2); G.fillStyle = gr; G.fillRect(0, 0, W, H);
  }
  function vignette(a = 0.7) {
    const vg = G.createRadialGradient(W / 2, H / 2, H * 0.3, W / 2, H / 2, H);
    vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, `rgba(0,0,0,${a})`); G.fillStyle = vg; G.fillRect(0, 0, W, H);
  }
  let GRAIN = null;
  function grain(T, a = 0.07) {                   // 胶片颗粒：6 张噪声图轮换
    if (!GRAIN) GRAIN = [0, 1, 2, 3, 4, 5].map(i => { const c = canvas(480, 270), g = c.getContext('2d'), d = g.createImageData(480, 270), r = rng(300 + i);
      for (let k = 0; k < d.data.length; k += 4) { const v = r() * 255; d.data[k] = d.data[k + 1] = d.data[k + 2] = v; d.data[k + 3] = 255; } g.putImageData(d, 0, 0); return c; });
    G.save(); G.globalAlpha = a; G.globalCompositeOperation = 'overlay'; G.drawImage(GRAIN[Math.floor(T * 30) % 6], 0, 0, W, H); G.restore();
  }
  function rays(x, y, t, o = {}) {                // 圣光：放射光芒 + 光环
    const r = rng(o.seed || 61), n = o.n || 28, L = o.len || 2400, col = o.color || '#ffe1aa', k = o.alpha ?? 1;
    G.save(); G.globalCompositeOperation = 'lighter';
    for (let i = 0; i < n; i++) { const a = r() * Math.PI * 2 + t * 0.03, wd = 0.012 + 0.03 * r();
      const gr = G.createRadialGradient(x, y, 0, x, y, L); gr.addColorStop(0, rgba(col, (0.1 + 0.1 * r()) * k)); gr.addColorStop(1, rgba(col, 0));
      G.fillStyle = gr; G.beginPath(); G.moveTo(x, y); G.lineTo(x + Math.cos(a - wd) * L, y + Math.sin(a - wd) * L); G.lineTo(x + Math.cos(a + wd) * L, y + Math.sin(a + wd) * L); G.fill(); }
    glowDot(x, y, o.core || 700, col, 0.45 * k);
    if (o.halo) { G.strokeStyle = rgba(col, 0.55 * k); G.lineWidth = 4; G.beginPath(); G.arc(x, y, o.halo, 0, 7); G.stroke(); G.lineWidth = 1.5; G.beginPath(); G.arc(x, y, o.halo * 1.1, 0, 7); G.stroke(); }
    G.restore();
  }

  // ---------- 粒子 ----------
  function dust(T, o = {}) {                      // 贯穿全片的漂浮光尘
    const r = rng(o.seed || 91), col = o.color || COLOR.gold; G.save(); G.globalCompositeOperation = 'lighter';
    for (let i = 0; i < (o.n || 46); i++) {
      const sp = 6 + 14 * r(), x = (r() * 2200 + T * (4 + 6 * r())) % 2200 - 140, y = (r() * 1300 + T * sp * (o.up ? -1 : 1) + 13000) % 1300 - 110, s = 1 + 2.5 * r();
      G.fillStyle = rgba(col, 0.12 + 0.25 * r() * (0.6 + 0.4 * Math.sin(T * 1.5 + i))); G.beginPath(); G.arc(x, y, s, 0, 7); G.fill();
    }
    G.restore();
  }
  function swarm(cx, cy, t, o = {}) {             // 一团绕心旋转的粒子，可在两种颜色间过渡（o.k）
    const r = rng(o.seed || 8), n = o.n || 700, rad = o.radius || 120, c0 = o.color || '#ffc35f', c1 = o.to || COLOR.ice, k = o.k || 0;
    const p = (h, i) => (parseInt(h.slice(1), 16) >> (16 - 8 * i)) & 255, ch = (i) => Math.round(mix(p(c0, i), p(c1, i), k));
    G.save(); G.globalCompositeOperation = 'lighter';
    for (let i = 0; i < n; i++) {
      const a = r() * 7 + t * (1.2 + r()) * (r() > 0.5 ? 1 : -1), d = rad * Math.sqrt(r()) * (1 - (o.tight || 0)) + 4, s = 1.5 + 2.5 * r();
      G.fillStyle = `rgba(${ch(0)},${ch(1)},${ch(2)},${0.4 + 0.5 * r()})`; G.fillRect(cx + Math.cos(a) * d * 1.3, cy + Math.sin(a) * d * 0.8, s, s);
    }
    glowDot(cx, cy, rad * 1.6, k > 0.5 ? c1 : c0, 0.25); G.restore();
  }
  // 沿折线路径流动的粒子河。path: [[x,y],...]；用 Catmull-Rom 插值
  function river(path, t, o = {}) {
    const n = path.length - 1, len = [0]; for (let i = 0; i < n; i++) len.push(len[i] + Math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1]));
    const at = (u) => { u = ((u % 1) + 1) % 1; const L = u * len[n]; let i = 0; while (i < n - 1 && len[i + 1] < L) i++;
      const k = (L - len[i]) / (len[i + 1] - len[i]), p0 = path[Math.max(0, i - 1)], p1 = path[i], p2 = path[i + 1], p3 = path[Math.min(n, i + 2)];
      const cr = (a, b, c, d) => 0.5 * (2 * b + (-a + c) * k + (2 * a - 5 * b + 4 * c - d) * k * k + (-a + 3 * b - 3 * c + d) * k * k * k);
      return [cr(p0[0], p1[0], p2[0], p3[0]), cr(p0[1], p1[1], p2[1], p3[1])]; };
    const r = rng(o.seed || 44), col = o.color || '#ffc35a'; G.save(); G.globalCompositeOperation = 'lighter';
    for (let i = 0; i < (o.n || 1200); i++) {
      const u = r() + (0.07 + 0.02 * r()) * t, ox = (r() - 0.5) * (o.spread || 26), oy = (r() - 0.5) * (o.spread || 26), [x1, y1] = at(u), [x0, y0] = at(u - 0.004);
      G.strokeStyle = rgba(col, 0.35 + 0.5 * r()); G.lineWidth = 1 + 2.2 * r();
      if (Math.abs(x1 - x0) < 300) { G.beginPath(); G.moveTo(x0 + ox, y0 + oy); G.lineTo(x1 + ox, y1 + oy); G.stroke(); }
    }
    G.restore();
  }
  // 点云：pts = [[x,y,亮度?],...]。morph 在两组点之间过渡（点数不等时循环取）
  function points(pts, o = {}) {
    const col = o.color || COLOR.ice, s = o.scale || 1, ox = o.x || 0, oy = o.y || 0, t = o.t || 0;
    G.save(); G.globalCompositeOperation = 'lighter';
    for (let i = 0; i < pts.length; i++) { const p = pts[i], l = p[2] ?? 0.7, z = 1.4 + 2 * l;
      G.fillStyle = rgba(col, (o.alpha ?? 1) * (0.35 + 0.6 * l)); G.fillRect(ox + p[0] * s + Math.sin(t * 2 + i) * 1.2, oy + p[1] * s + Math.cos(t * 1.7 + i * 0.7) * 1.2, z, z); }
    G.restore();
  }
  function morph(a, b, k, o = {}) {
    const n = Math.max(a.length, b.length), r = rng(o.seed || 5), out = new Array(n), e = ease(k);
    for (let i = 0; i < n; i++) { const p = a[i % a.length], q = b[i % b.length], d = (r() - 0.5) * (o.scatter || 260) * Math.sin(Math.PI * e), d2 = (r() - 0.5) * (o.scatter || 260) * Math.sin(Math.PI * e);
      out[i] = [mix(p[0], q[0], e) + d, mix(p[1], q[1], e) + d2, mix(p[2] ?? 0.7, q[2] ?? 0.7, e)]; }
    return out;
  }
  // 把一段文字或一张图采样成点云（文字在页面里现算，图片建议用 scripts/process.py points 预处理）
  function textPoints(s, o = {}) {
    const c = canvas(W, 400), g = c.getContext('2d'); g.font = `${o.weight || 900} ${o.size || 220}px ${o.font || SANS}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#fff'; g.fillText(s, W / 2, 200);
    const d = g.getImageData(0, 0, W, 400).data, cand = [], step = o.step || 4;
    for (let y = 0; y < 400; y += step) for (let x = 0; x < W; x += step) if (d[(y * W + x) * 4 + 3] > 128) cand.push([x - W / 2, y - 200, 0.8]);
    const r = rng(o.seed || 3), n = o.n || 2400; return Array.from({ length: n }, () => { const p = cand[Math.floor(r() * cand.length)] || [0, 0, 0]; return [p[0] + r() * step, p[1] + r() * step, 0.4 + 0.6 * r()]; });
  }
  function ringPoints(rad, n = 2400, seed = 4) { const r = rng(seed); return Array.from({ length: n }, () => { const a = r() * Math.PI * 2, d = rad + (r() - 0.5) * 14; return [Math.cos(a) * d, Math.sin(a) * d, 0.4 + 0.6 * r()]; }); }

  // ---------- 碎裂 ----------
  const SHARDS = {};
  function shards(size, n = 6, seed = 4) {         // 预先切好的三角碎片网格
    const key = size + '|' + n + '|' + seed; if (SHARDS[key]) return SHARDS[key];
    const r = rng(seed), pts = [], tris = [];
    for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) pts.push([i / n * size + (i > 0 && i < n ? (r() - 0.5) * size * 0.11 : 0), j / n * size + (j > 0 && j < n ? (r() - 0.5) * size * 0.11 : 0)]);
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const a = j * (n + 1) + i, b = a + 1, c = a + n + 1, d = c + 1; tris.push([pts[a], pts[b], pts[d]], [pts[a], pts[d], pts[c]]); }
    tris.forEach(tr => { tr.v = [(r() - 0.5) * 2, (r() - 0.7) * 2]; tr.rot = (r() - 0.5) * 4; });
    return (SHARDS[key] = tris);
  }
  // 把一张正方形图（img/canvas）在 (cx,cy) 处碎开，k 为 0..1
  function shatter(img, cx, cy, size, k, o = {}) {
    if (k <= 0) { G.drawImage(img, cx - size / 2, cy - size / 2, size, size); return; }
    if (k >= 1) return;
    const e = ease(k), far = o.spread || size * 0.7;
    shards(size, o.n || 6, o.seed || 4).forEach(tr => {
      const mx = (tr[0][0] + tr[1][0] + tr[2][0]) / 3, my = (tr[0][1] + tr[1][1] + tr[2][1]) / 3;
      G.save(); G.globalAlpha *= 1 - k;
      G.translate(cx - size / 2 + mx + tr.v[0] * far * e, cy - size / 2 + my + tr.v[1] * far * e + far * 0.75 * e * e); G.rotate(tr.rot * e); G.translate(-mx, -my);
      G.beginPath(); G.moveTo(...tr[0]); G.lineTo(...tr[1]); G.lineTo(...tr[2]); G.closePath(); G.clip(); G.drawImage(img, 0, 0, size, size); G.restore();
    });
  }
  // 圆窗：把任意图裁成发光圆形徽章，返回可交给 shatter 的方形画布
  function medallion(img, size = 256, tint = COLOR.gold) {
    const c = canvas(size, size), g = c.getContext('2d'); g.beginPath(); g.arc(size / 2, size / 2, size / 2 - 2, 0, 7); g.clip();
    g.fillStyle = COLOR.bg; g.fillRect(0, 0, size, size); if (img) g.drawImage(img, 0, 0, size, size);
    g.globalCompositeOperation = 'source-atop'; g.fillStyle = rgba(tint, 0.18); g.fillRect(0, 0, size, size); return c;
  }

  // ---------- 时间线 ----------
  /* film({ shots: [[起, 止, draw(t), {push, dust}]...], anchors: [[配音时间, 设计时间]...], overlay(T) })
   * - shots 用“设计时间”书写；录好配音后只改 anchors，画面自动跟着配音伸缩，不用重排镜头。
   * - push: true 的镜头以“推进并模糊上一镜”的方式切入，其余镜头短暗场切入。 */
  function film(cfg) {
    const shots = cfg.shots, end = shots[shots.length - 1][1];
    const anchors = (cfg.anchors && cfg.anchors.length ? cfg.anchors : [[0, 0], [end, end]]).slice();
    if (anchors[0][0] > 0) anchors.unshift([0, 0]);
    const duration = anchors[anchors.length - 1][0];
    const toDesign = (n) => { for (let i = 1; i < anchors.length; i++) if (n <= anchors[i][0]) { const [n0, o0] = anchors[i - 1], [n1, o1] = anchors[i]; return o0 + (o1 - o0) * (n - n0) / Math.max(1e-6, n1 - n0); } return end - 0.01; };
    const toVoice = (o) => { for (let i = 1; i < anchors.length; i++) if (o <= anchors[i][1]) { const [n0, o0] = anchors[i - 1], [n1, o1] = anchors[i]; return n0 + (n1 - n0) * (o - o0) / Math.max(1e-6, o1 - o0); } return duration; };
    let main = null, buf = null;
    const reset = (g) => { g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.filter = 'none'; g.fillStyle = '#000'; g.fillRect(0, 0, W, H); };
    const drawShot = (s, t) => { G.save(); s[2](t); G.restore(); };
    function renderAt(T) {
      G = main; reset(G);
      T = clamp(T, 0, end - 0.001);
      let idx = shots.findIndex(([a, b]) => T >= a && T < b); if (idx < 0) idx = shots.length - 1;
      const s = shots[idx], t = T - s[0], dur = s[1] - s[0], opt = s[3] || {};
      drawShot(s, t); G.setTransform(1, 0, 0, 1, 0, 0);
      if (cfg.dust !== false && opt.dust !== false) dust(T, cfg.dust || {});
      if (opt.push && idx > 0 && t < 0.45) {
        const p = shots[idx - 1], k = t / 0.45; buf = buf || canvas(W, H); const bg2 = buf.getContext('2d'); reset(bg2);
        G = bg2; drawShot(p, p[1] - p[0] - 0.001 + t); G = main;
        G.save(); G.globalAlpha = 1 - ease(k); const z = 1 + 0.9 * k * k; G.translate(W / 2, H / 2); G.scale(z, z); G.translate(-W / 2, -H / 2); G.filter = `blur(${k * 10}px)`; G.drawImage(buf, 0, 0); G.restore();
      } else { const fin = 1 - seg(t, 0, idx === 0 ? 0.6 : 0.22); if (fin > 0) { G.fillStyle = `rgba(0,0,0,${fin})`; G.fillRect(0, 0, W, H); } }
      const next = shots[idx + 1];
      if (next ? !(next[3] || {}).push : true) { const fo = seg(t, dur - (next ? 0.12 : 0.4), dur); if (fo > 0) { G.fillStyle = `rgba(0,0,0,${fo * (next ? 0.8 : 1)})`; G.fillRect(0, 0, W, H); } }
      if (cfg.overlay) { G.save(); cfg.overlay(T); G.restore(); }
      grain(T, root.FX_GRAIN ?? cfg.grain ?? 0.07);
    }
    const api = { duration, end, toDesign, toVoice, renderAt, shots,
      mount(cv) { main = cv.getContext('2d'); G = main; return api; },
      frame(n) { renderAt(toDesign(n)); } };
    return api;
  }

  root.FX = { W, H, COLOR, SERIF, SANS, rng, clamp, mix, seg, ease, canvas, rgba, loadImage, get ctx() { return G; }, use(g) { G = g; },
    text, measure, rise, typewriter, glitch, glowDot, bg, vignette, grain, rays, dust, swarm, river, points, morph, textPoints, ringPoints, shards, shatter, medallion, film };
})(typeof window !== 'undefined' ? window : globalThis);
