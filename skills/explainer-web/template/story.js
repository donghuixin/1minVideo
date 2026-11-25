/* story.js —— 示例故事《月亮为什么会变形》。换题材时只改这个文件：
 * 1) 每个镜头是一个 draw(t) 函数，t 从 0 开始；2) SHOTS 里写每镜的设计时间；
 * 3) 有配音后，把 ANCHORS 换成 scripts/voice.py 输出的 anchors.json，CAPTIONS 换成它输出的字幕。
 * 画面全部由几何关系算出，是示意图，不是按比例的天文图。 */
const { W, H, COLOR, seg, ease, mix, rng } = FX;
const MOON = '#f3ead2', SUN = '#ffcf7a';
const g2 = () => FX.ctx;

// 月相：phi = 月亮绕地球转过的角度，0 为新月，π 为满月
function moonPhase(x, y, r, phi, glow = 1) {
  const g = g2(), k = Math.cos(phi), waxing = Math.sin(phi) >= 0;
  FX.glowDot(x, y, r * 2.6, MOON, 0.18 * glow * (1 - k) / 2);
  g.save(); g.beginPath(); g.arc(x, y, r, 0, 7); g.clip();
  g.fillStyle = '#1b1a1d'; g.fillRect(x - r, y - r, 2 * r, 2 * r);
  g.fillStyle = MOON; g.beginPath(); g.arc(x, y, r, -Math.PI / 2, Math.PI / 2, !waxing); g.fill();
  g.fillStyle = k > 0 ? '#1b1a1d' : MOON; g.beginPath(); g.ellipse(x, y, Math.abs(k) * r, r, 0, 0, 7); g.fill();
  g.restore();
  g.strokeStyle = 'rgba(243,234,210,0.25)'; g.lineWidth = 1.5; g.beginPath(); g.arc(x, y, r, 0, 7); g.stroke();
}
function stars(t, n = 140) { const g = g2(), r = rng(7); g.fillStyle = '#cfe0ff'; for (let i = 0; i < n; i++) { g.globalAlpha = 0.15 + 0.4 * r() * (0.6 + 0.4 * Math.sin(t * 1.3 + i)); g.fillRect(r() * W, r() * H, 1.6, 1.6); } g.globalAlpha = 1; }

// 1. 钩子：八个月相依次亮起，问题逐字打出
function shotHook(t) {
  FX.bg('#10121c', '#000'); stars(t);
  for (let i = 0; i < 8; i++) { const a = seg(t, 0.3 + i * 0.22, 0.7 + i * 0.22); if (a > 0) { g2().globalAlpha = a; moonPhase(260 + i * 200, 420, 70, (i + 0.5) / 8 * Math.PI * 2, a); g2().globalAlpha = 1; } }
  FX.typewriter(['月亮为什么会变形？'], 560, 760, seg(t, 2.2, 3.8), { size: 88, hi: [0, 6, COLOR.gold] });
  FX.vignette();
}
// 2. 误解：一张“地球影子”的圆窗，随后碎掉
let BADGE = null;
function shotMyth(t) {
  FX.bg('#12100d', '#000');
  if (!BADGE) { const c = FX.canvas(512, 512), g = c.getContext('2d'); g.fillStyle = '#0b0a09'; g.fillRect(0, 0, 512, 512);
    g.fillStyle = MOON; g.beginPath(); g.arc(256, 256, 150, 0, 7); g.fill(); g.fillStyle = 'rgba(10,8,8,0.92)'; g.beginPath(); g.arc(380, 200, 190, 0, 7); g.fill(); BADGE = FX.medallion(c, 512); }
  const k = seg(t, 2.0, 2.9), g = g2();
  g.save(); g.globalAlpha = seg(t, 0.2, 0.7); g.strokeStyle = FX.rgba(COLOR.gold, 0.9 - 0.6 * k); g.lineWidth = 3; g.beginPath(); g.arc(960, 470, 262, 0, 7); g.stroke();
  FX.shatter(BADGE, 960, 470, 512, k); g.restore();
  FX.rise('被地球的影子挡住了？', 960, 850, 0.5, t, { size: 64, out: 2.0 });
  FX.rise('那是月食，不是月相', 960, 850, 2.6, t, { size: 64, color: COLOR.gold });
  FX.vignette();
}
// 3. 机制：太阳光从左边来，月亮绕地球转；右上角是“从地球看到的样子”
function shotOrbit(t) {
  FX.bg('#0d0f18', '#000'); stars(t, 90);
  const g = g2(), ex = 900, ey = 600, R = 300, phi = Math.PI * 2 * ease(seg(t, 1.0, 7.4)) + 0.35;
  g.save(); g.globalCompositeOperation = 'lighter'; FX.glowDot(-80, ey, 620, SUN, 0.7); g.restore();
  FX.river([[-60, ey - 180], [500, ey - 150], [1100, ey - 170], [2000, ey - 160]], t * 2, { n: 260, spread: 420, color: SUN });
  FX.text('太阳光', 150, ey - 330, { size: 30, font: FX.SANS, weight: 500, color: SUN, alpha: seg(t, 0.4, 1) });
  g.strokeStyle = 'rgba(200,210,255,0.22)'; g.setLineDash([6, 10]); g.lineWidth = 2; g.beginPath(); g.arc(ex, ey, R, 0, 7); g.stroke(); g.setLineDash([]);
  FX.glowDot(ex, ey, 110, COLOR.ice, 0.35); g.fillStyle = '#3f77c9'; g.beginPath(); g.arc(ex, ey, 46, 0, 7); g.fill();
  g.fillStyle = 'rgba(0,0,10,0.55)'; g.beginPath(); g.arc(ex, ey, 46, -Math.PI / 2, Math.PI / 2); g.fill();
  FX.text('地球', ex, ey + 84, { size: 26, font: FX.SANS, weight: 500, color: '#b9c9e8' });
  // 月亮在轨道上：phi=0 时位于地球与太阳之间（左侧）。被照亮的永远是朝向太阳的那一半
  const mx = ex - Math.cos(phi) * R, my = ey - Math.sin(phi) * R;
  g.save(); g.beginPath(); g.arc(mx, my, 30, 0, 7); g.clip(); g.fillStyle = '#1b1a1d'; g.fillRect(mx - 30, my - 30, 60, 60); g.fillStyle = MOON; g.fillRect(mx - 30, my - 30, 30, 60); g.restore();
  FX.glowDot(mx - 14, my, 70, MOON, 0.3);
  g.strokeStyle = FX.rgba(COLOR.gold, 0.5); g.lineWidth = 2; g.beginPath(); g.moveTo(ex, ey); g.lineTo(mx, my); g.stroke();
  // 从地球看
  const a = seg(t, 0.6, 1.2); g.save(); g.globalAlpha = a;
  g.strokeStyle = FX.rgba(COLOR.gold, 0.6); g.lineWidth = 2; g.strokeRect(1420, 150, 380, 430);
  FX.text('从地球看到的', 1610, 200, { size: 30, font: FX.SANS, weight: 500, color: COLOR.gold });
  moonPhase(1610, 380, 120, phi); g.restore();
  FX.rise('亮的一半，始终朝着太阳', 700, 990, 1.6, t, { size: 54, out: 6.4 });
  FX.vignette(0.6);
}
// 4. 结论：轨道上的光点重排成一句话
let RING = null, WORD = null;
function shotAnswer(t) {
  FX.bg('#10121c', '#000'); stars(t, 90);
  RING = RING || FX.ringPoints(300, 2600); WORD = WORD || FX.textPoints('变的是角度', { size: 230, n: 2600 });
  const pts = FX.morph(RING, WORD, seg(t, 0.4, 2.2));
  FX.points(pts, { x: 960, y: 470, color: mix(0, 1, seg(t, 0.4, 2.2)) > 0.5 ? COLOR.gold : COLOR.ice, t });
  FX.rise('月亮一直亮着一半', 960, 800, 2.4, t, { size: 60 });
  FX.rise('示意图 · 未按比例', 960, 1010, 2.8, t, { size: 22, font: FX.SANS, weight: 400, color: '#77736b' });
  FX.vignette();
}

const SHOTS = [[0, 5, shotHook], [5, 9.2, shotMyth], [9.2, 17.2, shotOrbit, { push: true }], [17.2, 22, shotAnswer, { push: true }]];
const ACTS = [[0, '问题'], [5, '误解'], [9.2, '机制'], [17.2, '答案']];
// 没有配音时：配音时间 = 设计时间。有配音后换成 anchors.json 的内容
const ANCHORS = [[0, 0], [22, 22]];
const CAPTIONS = [[0.4, 4.8, '月亮每个月都会从月牙变成满月，再变回去。'], [5.2, 9.0, '很多人以为，那是地球的影子挡住了它。其实那是月食。'], [9.6, 17.0, '月亮被太阳照亮的永远是半个球，它绕地球转，我们看到的亮面就时多时少。'], [17.6, 21.6, '月亮没有变，变的是我们看它的角度。']];
window.STORY = { film: FX.film({ shots: SHOTS, anchors: ANCHORS, dust: { color: '#cfe0ff', n: 30 } }), acts: ACTS, captions: CAPTIONS, audio: null };
