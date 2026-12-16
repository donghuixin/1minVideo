/* sprite.js —— 帧动画角色（Q 版小人、吉祥物）：按时间画出某个角色某个动作的当前帧，可逐帧录制。
 *
 * 素材：每个角色每个动作一组 PNG，文件名 {角色}_{动作}_{帧号}.png，放在 assets/sprite/。
 * 用法：
 *   <script src="sprite.js"></script>
 *   SPRITE.setup({ base: 'assets/sprite/', who: ['claude', 'gpt'], poses: { writing: [0.667, 0.35, 'bob'], smug: [1.333, 1.333, 'sway'] } });
 *   STORY.ready = Promise.all([..., SPRITE.ready()]);
 *   SPRITE.draw(g, 'gpt', 'smug', t, 1800, 920, 180, alpha);      // 脚底中心在 (1800, 920)，高 180
 *   SPRITE.react(g, t, REACT, L, { x: 1810, y: 922, h: 178 });     // 按台词弹出的小反应
 *
 * 动作参数 [一轮秒数, 附加动作周期, 附加动作]：一轮里平均播完全部帧；附加动作叠在帧动画上，让角色有“呼吸”——
 *   bob 上下点头（写字）、breath 轻微伸缩（思考、沮丧）、sway 左右摇摆（悠闲、得意）、shake 抖动（慌张）。
 * 只依赖 t，不依赖真实时钟，所以录制时每一帧都是确定的。
 */
(function () {
  let CFG = { base: 'assets/sprite/', who: [], poses: {}, frames: 4, size: 512, footY: 481.28 }, IM = {}, P = null;
  const DEFAULT_POSES = { writing: [0.667, 0.35, 'bob'], thinking: [2.4, 2.4, 'breath'], panic: [0.571, 0.24, 'shake'],
    depressed: [2.727, 2.727, 'breath'], relaxed: [1.714, 1.714, 'sway'], smug: [1.333, 1.333, 'sway'] };
  function setup(cfg) { CFG = Object.assign(CFG, cfg); if (!cfg.poses) CFG.poses = DEFAULT_POSES; P = null; return SPRITE; }
  function ready() {
    if (P) return P;
    const jobs = [];
    for (const w of CFG.who) for (const p of Object.keys(CFG.poses)) for (let i = 0; i < CFG.frames; i++) {
      const im = new Image(); IM[w + '/' + p + '/' + i] = im;
      jobs.push(new Promise(r => { im.onload = r; im.onerror = r; im.src = `${CFG.base}${w}_${p}_${i}.png`; }));
    }
    return (P = Promise.all(jobs));
  }
  const PH = (who) => (CFG.who.indexOf(who) * 0.23) % 1;
  function transform(kind, v) {   // v ∈ [0,1]，一个附加动作周期里从 0 到 1 再回到 0
    if (kind === 'bob') return { dy: 1.5 * v, sx: 1 + 0.012 * v, sy: 1 - 0.012 * v, rot: 0 };
    if (kind === 'breath') return { dy: 0, sx: 1 + 0.01 * v, sy: 1 - 0.01 * v, rot: 0 };
    if (kind === 'sway') return { dy: 0, sx: 1, sy: 1, rot: (-1.2 + 2.4 * v) * Math.PI / 180 };
    if (kind === 'shake') return { dy: (v - 0.5) * 2, sx: 1, sy: 1, rot: (v - 0.5) * 1.6 * Math.PI / 180, dx: (v < 0.5 ? -2 : 2) };
    return { dy: 0, sx: 1, sy: 1, rot: 0 };
  }
  function draw(g, who, pose, t, cx, footY, h, alpha = 1, o = {}) {
    const [cyc, act, kind] = CFG.poses[pose]; const tt = t + (o.phase ?? PH(who));
    const f = Math.floor(((tt % cyc) + cyc) % cyc / cyc * CFG.frames) % CFG.frames;
    const im = IM[who + '/' + pose + '/' + f]; if (!im || !im.width || alpha <= 0) return;
    const p = ((tt % act) + act) % act / act, v = (1 - Math.cos(2 * Math.PI * p)) / 2, m = transform(kind, v), s = h / CFG.size;
    g.save(); g.globalAlpha *= alpha; g.translate(cx + (m.dx || 0) * s, footY + m.dy * s); g.rotate(m.rot);
    g.scale(s * m.sx * (o.flip ? -1 : 1), s * m.sy); g.drawImage(im, -CFG.size / 2, -CFG.footY, CFG.size, CFG.size); g.restore();
  }
  // REACT: [[起句键, 止句键|null, 角色, 动作, {x,y}?], …]；L(键) 给出句子开始时刻，end(键) 给出结束时刻
  function react(g, t, REACT, L, end, o = {}) {
    REACT.forEach(([k0, k1, who, pose, pos], i) => {
      const t0 = L(k0) - 0.1, t1 = end(k1 || k0) + 0.35; if (t < t0 - 0.05 || t > t1 + 0.3) return;
      const a = Math.min(Math.max(0, Math.min(1, (t - t0) / 0.18)), 1 - Math.max(0, Math.min(1, (t - t1) / 0.25))); if (a <= 0) return;
      const k = Math.max(0, Math.min(1, (t - t0) / 0.35)), c = 1.70158, q = k - 1, pop = 1 + (c + 1) * q * q * q + c * q * q;
      const x = (pos && pos.x) ?? o.x ?? 1810, y = (pos && pos.y) ?? o.y ?? 922, s = 0.6 + 0.4 * pop;
      g.save(); g.translate(x, y); g.scale(s, s); g.translate(-x, -y); draw(g, who, pose, t + i * 0.31, x, y, o.h || 178, a); g.restore();
      if (o.label) o.label(g, who, x, y, a);
    });
  }
  window.SPRITE = { setup, ready, draw, react, DEFAULT_POSES };
})();
