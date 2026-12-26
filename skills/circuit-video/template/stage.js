/* stage.js —— 融合 fx.js 发光粒子引擎、Apple 深色毛玻璃卡片与真实 KiCad 逐拍数据的电路卡点舞台。
 * 所有画面均为时间 t 的纯函数：双击 index.html 可拖动预览，也可直接交给 record.py 逐帧无损录制 60fps 成片。 */
(function () {
  const DATA = window.PCB_STAGE;
  if (!DATA) return;
  const { board, tl, opts } = DATA;
  const W = opts.width || 1920, H = opts.height || 1080;
  const cv = document.getElementById('stage');
  cv.width = W; cv.height = H;
  cv.style.aspectRatio = `${W}/${H}`;
  const g = cv.getContext('2d');
  if (location.search.includes('record')) document.body.classList.add('record');

  const PAL = ['#ff6b4a', '#64d2ff', '#fbbf24', '#a78bfa', '#2ec4b6', '#f472b6', '#a3e635', '#4f8cff'];
  const layerColor = {};
  board.copper.forEach((l, i) => {
    layerColor[l] = l === 'F.Cu' ? PAL[0] : (l === 'B.Cu' ? PAL[PAL.length - 1] : PAL[1 + (i % (PAL.length - 2))]);
  });

  // 预计算每层最后一个事件序号、主芯片点云目标、以及用于 FX.river 的关键走线链
  const lastEvOfLayer = {};
  tl.events.forEach((e, idx) => {
    if (e.layer) lastEvOfLayer[e.layer] = idx;
    (e.items || []).forEach(it => {
      const [k, s] = it.split(':'), j = +s;
      if (k === 'seg') lastEvOfLayer[board.segments[j].layer] = idx;
      if (k === 'zone') lastEvOfLayer[board.zones[j].layer] = idx;
    });
  });

  const portrait = H > W;
  const u = (portrait ? W : H) / 1080;
  const vbox = portrait
    ? [W * 0.06, H * 0.19, W * 0.94, H * 0.63]
    : [W * 0.05, H * 0.14, W * 0.77, H * 0.85];
  const [x0, y0, x1, y1] = board.bbox;
  const bw = Math.max(1e-3, x1 - x0), bh = Math.max(1e-3, y1 - y0);
  const sc = Math.min((vbox[2] - vbox[0]) / bw, (vbox[3] - vbox[1]) / bh);
  const ox = vbox[0] + ((vbox[2] - vbox[0]) - bw * sc) * 0.5;
  const oy = vbox[1] + ((vbox[3] - vbox[1]) - bh * sc) * 0.5;

  // 支持 2D 俯视到 2.5D 多层悬浮晶格的平滑插值（tilt: 0..1）
  function project(x, y, li, tilt) {
    let px = ox + (x - x0) * sc, py = oy + (y - y0) * sc;
    if (tilt <= 0.001) return [px, py];
    const cx = (vbox[0] + vbox[2]) * 0.5, cy = (vbox[1] + vbox[3]) * 0.52;
    const dx = px - cx, dy = py - cy;
    const mid = (board.copper.length - 1) * 0.5;
    const z = (mid - li) * 34 * u * tilt;
    const rx = dx * (1 - 0.10 * tilt) - dy * 0.24 * tilt;
    const ry = dy * (1 - 0.34 * tilt) + dx * 0.08 * tilt - z;
    return [cx + rx, cy + ry];
  }

  // 主芯片点云：从漫天原理图星云 morph 聚合成真实 BGA 金色焊盘阵
  const mainIdx = Math.max(0, board.footprints.findIndex(f => f.ref === tl.main));
  const mainFp = board.footprints[mainIdx] || board.footprints[0] || { x: (x0 + x1) / 2, y: (y0 + y1) / 2, pads: [] };
  const rCloud = FX.rng(17);
  const N_PTS = 900;
  const cloudSrc = Array.from({ length: N_PTS }, (_, i) => {
    const a = (i / N_PTS) * Math.PI * 10 + rCloud() * 0.5, d = (90 + 360 * Math.sqrt(rCloud())) * u;
    const [mx, my] = project(mainFp.x, mainFp.y, 0, 0);
    return [mx + Math.cos(a) * d, my + Math.sin(a) * d * 0.68, 0.4 + 0.6 * rCloud()];
  });
  const padsList = mainFp.pads.length ? mainFp.pads : [{ x: mainFp.x, y: mainFp.y }];
  const cloudDst = Array.from({ length: N_PTS }, (_, i) => {
    const q = padsList[i % padsList.length];
    const [px, py] = project(q.x, q.y, 0, 0);
    return [px + (rCloud() - 0.5) * 4 * u, py + (rCloud() - 0.5) * 4 * u, 0.85];
  });

  // 挑出最长/最宽的一批走线折线供 FX.river 跑发光电流粒子
  const riverSegs = board.segments
    .map((s, idx) => ({ s, idx, len: Math.hypot(s.b[0] - s.a[0], s.b[1] - s.a[1]) * (1 + s.w * 2) }))
    .sort((a, b) => b.len - a.len)
    .slice(0, 22);

  // DRC 红色报错卡片离屏画布（交给 FX.shatter 做玻璃碎裂）
  const drcCard = document.createElement('canvas');
  drcCard.width = 420; drcCard.height = 420;
  (function paintDrc() {
    const c = drcCard.getContext('2d');
    c.fillStyle = 'rgba(34,16,20,0.95)';
    c.strokeStyle = '#ff453a'; c.lineWidth = 4;
    c.beginPath(); c.roundRect(20, 70, 380, 280, 24); c.fill(); c.stroke();
    c.fillStyle = '#ff453a'; c.font = '700 26px sans-serif'; c.fillText('▲ 设计规则检查 (DRC)', 46, 120);
    c.fillStyle = '#f5f5f7'; c.font = '500 20px sans-serif';
    ['违规: BGA 扇出间距检查', '违规: 差分对相位容差', '违规: 电源平面回流过孔', '违规: 丝印焊盘重叠 × 9'].forEach((s, i) => {
      c.fillText('• ' + s, 48, 168 + i * 40);
    });
  })();

  function glassCard(x, y, w, h, r, borderCol) {
    g.save();
    g.fillStyle = 'rgba(24,26,34,0.90)';
    g.strokeStyle = borderCol || 'rgba(255,255,255,0.10)';
    g.lineWidth = Math.max(1, 1.5 * u);
    g.beginPath(); g.roundRect(x, y, w, h, r); g.fill(); g.stroke();
    g.restore();
  }

  function beatPulse(t) {
    const bd = Math.max(0.2, tl.beat_dur);
    let best = 0, heavy = false;
    for (let i = 0; i < tl.beats.length; i++) {
      const dt = t - tl.beats[i];
      if (dt >= 0 && dt < bd * 0.72) {
        const v = Math.exp(-dt / (bd * 0.17));
        if (v > best) { best = v; heavy = tl.heavy[i]; }
      }
    }
    return [best, heavy];
  }

  // Q 版发光几何吉祥物（带 writing 点头 / panic 慌张抖动 / smug 墨镜得意摇摆）
  function drawMascot(cx, cy, size, pose, hatCol, t, jump) {
    g.save();
    const bob = pose === 'writing' ? Math.sin(t * 14) * 3 * u : 0;
    const shake = pose === 'panic' ? Math.sin(t * 46) * 4.5 * u : 0;
    const rot = pose === 'smug' ? Math.sin(t * 5) * 0.08 : (pose === 'panic' ? Math.sin(t * 36) * 0.06 : 0);
    g.translate(cx + shake, cy - jump * size * 0.36 + bob);
    g.rotate(rot);
    const s = size / 15;
    // 脚底发光投影
    FX.use(g);
    FX.glowDot(0, 0, size * 0.75, hatCol, 0.25);
    const rows = [
      '....HHHHHHH....',
      '..HHHHHHHHHHH..',
      '...BBBBBBBBB...',
      '..BBBBBBBBBBB..',
      pose === 'smug' ? '..GGGGGGGGGGG..' : '..BBBEBBBEBBB..',
      '..BBBBBBBBBBB..',
      '.BBBBBBBBBBBBB.',
      '..BBBBBBBBBBB..',
      '...BB.BBB.BB...',
      '...BB.....BB...',
    ];
    rows.forEach((row, r) => {
      for (let c = 0; c < row.length; c++) {
        const ch = row[c]; if (ch === '.') continue;
        g.fillStyle = ch === 'H' ? hatCol : (ch === 'E' ? '#121521' : (ch === 'G' ? '#0f172a' : '#e4986e'));
        g.fillRect((c - 7.5) * s, (r - 10) * s, s + 0.5, s + 0.5);
      }
    });
    if (pose === 'smug') {
      g.fillStyle = '#64d2ff';
      g.fillRect(-3.5 * s, -5.8 * s, 2.2 * s, 0.7 * s);
      g.fillRect(1.2 * s, -5.8 * s, 2.2 * s, 0.7 * s);
    }
    g.restore();
  }

  function drawIntroCli(t, alpha) {
    if (alpha <= 0.005) return;
    g.save();
    g.globalAlpha = alpha;
    const cw = Math.min(W * 0.84, 980 * u), ch = 360 * u;
    const cx = (W - cw) * 0.5, cy = (H - ch) * 0.46;
    glassCard(cx, cy, cw, ch, 28 * u, 'rgba(255,255,255,0.14)');
    // 顶部三圆点
    ['#ff5f57', '#febc2e', '#28c840'].forEach((c, i) => {
      g.fillStyle = c; g.beginPath(); g.arc(cx + (28 + i * 22) * u, cy + 26 * u, 6.5 * u, 0, 7); g.fill();
    });
    g.fillStyle = '#86868b'; g.font = `600 ${17 * u}px monospace`;
    g.fillText('claude-code · pcb-engine', cx + 104 * u, cy + 32 * u);

    // 附件胶囊标签
    const pillY = cy + 68 * u;
    [`📎 ${opts.boardName || 'board.kicad_pcb'}`, '📎 schematic.kicad_sch', `⚡ ${board.copper.length} 层叠层约束`].forEach((tag, i) => {
      const px = cx + (32 + i * 238) * u;
      g.fillStyle = 'rgba(10,132,255,0.14)'; g.strokeStyle = 'rgba(100,210,255,0.45)'; g.lineWidth = 1.2 * u;
      g.beginPath(); g.roundRect(px, pillY, 222 * u, 36 * u, 18 * u); g.fill(); g.stroke();
      g.fillStyle = '#64d2ff'; g.font = `600 ${15 * u}px sans-serif`;
      g.fillText(tag, px + 14 * u, pillY + 23 * u);
    });

    // 打字机逐字敲入提示词，随后变成蓝色发送气泡
    const tEnd = Math.max(0.6, tl.start - 0.35);
    const kType = FX.seg(t, 0.1, tEnd * 0.72);
    const sent = t >= tEnd * 0.76;
    const promptLine = opts.hook || `从空白工程画完这块 ${board.copper.length} 层板，主芯片 ${tl.main} 扇出并过 DRC`;
    if (sent) {
      const pop = FX.ease(FX.seg(t, tEnd * 0.76, tEnd * 0.92));
      const bw2 = cw - 80 * u, bh2 = 84 * u;
      g.fillStyle = '#0a84ff';
      g.shadowColor = 'rgba(10,132,255,0.55)'; g.shadowBlur = 28 * u * pop;
      g.beginPath(); g.roundRect(cx + 40 * u, cy + 136 * u, bw2, bh2, 22 * u); g.fill();
      g.shadowBlur = 0;
      g.fillStyle = '#fff'; g.font = `600 ${24 * u}px sans-serif`;
      g.fillText(promptLine, cx + 66 * u, cy + 186 * u);
    } else {
      FX.use(g);
      FX.typewriter([promptLine], cx + 42 * u, cy + 178 * u, kType, {
        size: 25 * u, font: 'sans-serif', weight: 600, color: '#f5f5f7', cursor: '#0a84ff',
        hi: [0, Math.max(0, promptLine.length - 7), '#e8b86a']
      });
    }
    g.fillStyle = '#86868b'; g.font = `500 ${17 * u}px sans-serif`;
    g.fillText(`BPM ${tl.bpm} · 真实焊盘与走线坐标 · 底鼓逐拍驱动`, cx + 42 * u, cy + ch - 34 * u);
    g.restore();
  }

  function renderAt(t) {
    FX.use(g);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalCompositeOperation = 'source-over';
    g.globalAlpha = 1;
    FX.bg('#0d1220', '#05060a');

    // 星图细网格
    const step = Math.max(26, Math.round(52 * u));
    g.strokeStyle = 'rgba(100,150,255,0.045)'; g.lineWidth = 1;
    g.beginPath();
    for (let x = 0; x < W; x += step) { g.moveTo(x, 0); g.lineTo(x, H); }
    for (let y = 0; y < H; y += step) { g.moveTo(0, y); g.lineTo(W, y); }
    g.stroke();

    const anticipate = opts.anticipate ?? 0.08;
    const bd = Math.max(0.22, tl.beat_dur * 0.85);
    const fpState = {}, segState = {}, viaState = {}, zoneState = {};
    let curEv = null, curIdx = -1, activeLayer = null;
    let prog = tl.progress[0], stage = 0, colorFlash = 0;
    let sweepLayer = null, sweepP = 0;

    for (let idx = 0; idx < tl.events.length; idx++) {
      const e = tl.events[idx], t0 = e.t - anticipate;
      if (t < t0) break;
      const p = FX.clamp((t - t0) / bd, 0, 1), pe = 1 - Math.pow(1 - p, 3);
      curEv = e; curIdx = idx;
      if (e.layer) activeLayer = e.layer;
      else if (e.kind === 'drc' || e.kind === 'via' || e.kind === 'fanout') activeLayer = null;
      prog = e.progress_from + (e.progress_to - e.progress_from) * pe;
      stage = e.stage;
      if (e.color_change && t >= e.t && t < e.t + bd) colorFlash = Math.max(colorFlash, 1 - (t - e.t) / bd);
      if (e.layer && lastEvOfLayer[e.layer] === idx && p >= 0.52 && p < 1) {
        sweepLayer = e.layer; sweepP = (p - 0.52) / 0.48;
      }
      (e.items || []).forEach(it => {
        const [k, s] = it.split(':'), j = +s;
        if (k === 'fp') fpState[j] = pe;
        else if (k === 'seg') segState[j] = pe;
        else if (k === 'via') viaState[j] = pe;
        else if (k === 'zone') zoneState[j] = pe;
      });
    }

    // 整面铜与收尾段自动平滑倾斜展开成 2.5D 多层悬浮晶格
    const firstPlaneEv = tl.events.find(e => e.kind === 'plane' || e.kind === 'drc');
    const tiltStart = firstPlaneEv ? firstPlaneEv.t - anticipate : tl.end;
    const drcEv = tl.events.find(e => e.kind === 'drc');
    const tiltBack = drcEv ? drcEv.t + bd * 1.4 : tl.end;
    const tilt = firstPlaneEv
      ? FX.ease(FX.seg(t, tiltStart, tiltStart + bd * 1.2)) * (1 - 0.55 * FX.ease(FX.seg(t, tiltBack, tiltBack + bd)))
      : 0;

    // 推进式开场转场（CLI 放大模糊冲进板子）
    const introOut = FX.seg(t, Math.max(0, tl.start - 0.48), tl.start + 0.05);
    const boardAlpha = FX.ease(FX.seg(t, Math.max(0, tl.start - 0.35), tl.start + 0.15));

    if (boardAlpha > 0.01) {
      g.save();
      g.globalAlpha = boardAlpha;
      const layerIdxOf = (name) => Math.max(0, board.copper.indexOf(name));

      // 1. 多层板框与半透明整面铜玻璃层
      const layersToDraw = tilt > 0.02 ? board.copper : [board.copper[0] || 'F.Cu'];
      layersToDraw.forEach((lname) => {
        const li = layerIdxOf(lname);
        g.strokeStyle = curEv && curEv.kind === 'drc' ? 'rgba(48,209,88,0.85)' : (tilt > 0.02 ? FX.rgba(layerColor[lname], 0.35) : 'rgba(92,132,214,0.75)');
        g.lineWidth = Math.max(1.5, (tilt > 0.02 ? 1.8 : 2.6) * u);
        g.beginPath();
        board.edges.forEach(([a, b]) => {
          const p0 = project(a[0], a[1], li, tilt), p1 = project(b[0], b[1], li, tilt);
          g.moveTo(p0[0], p0[1]); g.lineTo(p1[0], p1[1]);
        });
        g.stroke();
      });

      Object.keys(zoneState).forEach(js => {
        const z = board.zones[+js], p = zoneState[js];
        if (!z || z.pts.length < 3) return;
        const li = layerIdxOf(z.layer), col = layerColor[z.layer] || '#2ec4b6';
        const act = activeLayer === z.layer || tilt > 0.1;
        g.fillStyle = FX.rgba(col, (act ? 0.20 : 0.09) * p);
        g.strokeStyle = FX.rgba(col, (act ? 0.55 : 0.22) * p);
        g.lineWidth = 1.6 * u;
        g.beginPath();
        z.pts.forEach(([x, y], k) => {
          const [px, py] = project(x, y, li, tilt);
          if (k === 0) g.moveTo(px, py); else g.lineTo(px, py);
        });
        g.closePath(); g.fill(); g.stroke();
      });

      // 2. 走线：已完成层压暗至 38%，正在画的层用 lighter 叠加霓虹双层辉光 + 线头白热火花
      for (const passAct of [false, true]) {
        g.save();
        if (passAct) g.globalCompositeOperation = 'lighter';
        Object.keys(segState).forEach(js => {
          const sg = board.segments[+js], p = segState[js];
          const isAct = activeLayer === null || sg.layer === activeLayer || p < 1;
          if (isAct !== passAct) return;
          const li = layerIdxOf(sg.layer), col = layerColor[sg.layer] || '#64d2ff';
          const [ax, ay] = project(sg.a[0], sg.a[1], li, tilt);
          let [bx, by] = project(sg.b[0], sg.b[1], li, tilt);
          if (p < 1) { bx = ax + (bx - ax) * p; by = ay + (by - ay) * p; }
          const w = Math.max(1.2, Math.max(1.5 * u, sg.w * sc));
          if (isAct) {
            g.strokeStyle = FX.rgba(col, 0.28); g.lineWidth = w + 5.5 * u;
            g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke();
            g.strokeStyle = FX.rgba(col, 0.92); g.lineWidth = w;
            g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke();
            if (p < 1) {
              FX.glowDot(bx, by, 14 * u, col, 0.85);
              g.fillStyle = '#fff9eb'; g.beginPath(); g.arc(bx, by, 2.6 * u, 0, 7); g.fill();
            }
          } else {
            g.strokeStyle = FX.rgba(col, 0.34); g.lineWidth = w;
            g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke();
          }
        });
        g.restore();
      }

      // 3. 真实走线上的发光电流粒子河（FX.river）
      const activeRivers = riverSegs.filter(r => segState[r.idx] >= 1);
      activeRivers.slice(0, 10).forEach((r, k) => {
        const li = layerIdxOf(r.s.layer), col = layerColor[r.s.layer] || '#ffb070';
        const p0 = project(r.s.a[0], r.s.a[1], li, tilt), p1 = project(r.s.b[0], r.s.b[1], li, tilt);
        if (Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > 24 * u) {
          FX.river([p0, [(p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5], p1], t * 2.4,
            { n: 28, spread: 3.5 * u, color: col, seed: 30 + k });
        }
      });

      // 4. 过孔（2.5D 展开时画出贯穿层间的发光垂直过孔柱）
      Object.keys(viaState).forEach(js => {
        const v = board.vias[+js], p = viaState[js];
        const [vx, vy] = project(v.x, v.y, 0, tilt);
        if (tilt > 0.04 && board.copper.length > 1) {
          const [bx, by] = project(v.x, v.y, board.copper.length - 1, tilt);
          g.strokeStyle = 'rgba(232,184,106,0.42)'; g.lineWidth = Math.max(1, 1.6 * u);
          g.beginPath(); g.moveTo(vx, vy); g.lineTo(bx, by); g.stroke();
        }
        const r = Math.max(2, v.d * sc * 0.5) * (0.6 + 0.4 * p);
        g.fillStyle = '#e8b86a'; g.beginPath(); g.arc(vx, vy, r, 0, 7); g.fill();
        g.fillStyle = '#05060a'; g.beginPath(); g.arc(vx, vy, r * 0.45, 0, 7); g.fill();
      });

      // 5. 主芯片点云坍缩登场（FX.morph + FX.rays）与真实器件焊盘
      const ev0 = tl.events[0];
      if (ev0 && t >= ev0.t - 0.45 && t < ev0.t + bd * 1.15) {
        const km = FX.clamp((t - (ev0.t - 0.42)) / (0.42 + bd * 0.55), 0, 1);
        const pts = FX.morph(cloudSrc, cloudDst, km, { scatter: 120 * u, seed: 11 });
        FX.points(pts, { color: km > 0.65 ? '#e8b86a' : '#64d2ff', alpha: 1 - FX.seg(t, ev0.t + bd * 0.4, ev0.t + bd * 1.1), t });
        if (t >= ev0.t - 0.05) {
          const [mx, my] = project(mainFp.x, mainFp.y, 0, tilt);
          const kr = 1 - FX.seg(t, ev0.t, ev0.t + bd * 1.1);
          FX.rays(mx, my, t, { n: 18, len: 420 * u, core: 180 * u, halo: (50 + (1 - kr) * 90) * u, color: '#e8b86a', alpha: kr * 0.8 });
        }
      }

      Object.keys(fpState).forEach(js => {
        const j = +js, f = board.footprints[j], p = fpState[js];
        const li = f.layer === 'B.Cu' ? Math.max(0, board.copper.length - 1) : 0;
        const dy = (1 - p) * 16 * u;
        const dim = (activeLayer && activeLayer !== f.layer && p >= 1 && Object.keys(segState).length > 0) ? 0.5 : 1;
        g.fillStyle = `rgba(232,184,106,${0.92 * dim})`;
        f.pads.forEach(q => {
          const [px, py] = project(q.x, q.y, li, tilt);
          const pw = Math.max(1.4, q.w * sc * 0.5), ph = Math.max(1.4, q.h * sc * 0.5);
          g.fillRect(px - pw, py - ph - dy, pw * 2, ph * 2);
        });
        if (p < 1 && j !== mainIdx) {
          const [fx, fy] = project(f.x, f.y, li, tilt);
          FX.glowDot(fx, fy - dy, (22 + 28 * p) * u, '#e8b86a', (1 - p) * 0.7);
        }
      });

      // 6. 左上毛玻璃「暗色原理图联动指认小窗」（在主芯片落地与扇出段弹出）
      const fanEv = tl.events.find(e => e.kind === 'fanout') || ev0;
      if (ev0 && t >= ev0.t + 0.1 && t < (fanEv ? fanEv.t + bd * 1.4 : ev0.t + 3)) {
        const ka = Math.min(FX.ease(FX.seg(t, ev0.t + 0.1, ev0.t + 0.45)),
                            1 - FX.ease(FX.seg(t, (fanEv ? fanEv.t + bd * 0.9 : ev0.t + 2.5), (fanEv ? fanEv.t + bd * 1.4 : ev0.t + 3))));
        if (ka > 0.02) {
          g.save(); g.globalAlpha *= ka;
          const sw = 270 * u, sh = 170 * u, sx = vbox[0] + 12 * u, sy = vbox[1] + 12 * u;
          glassCard(sx, sy, sw, sh, 20 * u, 'rgba(100,210,255,0.45)');
          g.fillStyle = '#64d2ff'; g.font = `600 ${14 * u}px sans-serif`;
          g.fillText(`原理图拓扑 · ${tl.main} 核心域`, sx + 16 * u, sy + 26 * u);
          // 绘制暗色化原理图符号示意框与引脚网络
          const icx = sx + sw * 0.52, icy = sy + sh * 0.58;
          g.strokeStyle = '#e8b86a'; g.lineWidth = 1.8 * u;
          g.strokeRect(icx - 38 * u, icy - 32 * u, 76 * u, 64 * u);
          g.fillStyle = '#e8b86a'; g.font = `700 ${15 * u}px monospace`;
          g.fillText(tl.main || 'U1', icx - 12 * u, icy + 5 * u);
          g.strokeStyle = 'rgba(100,210,255,0.75)'; g.lineWidth = 1.3 * u;
          for (let k = -2; k <= 2; k++) {
            g.beginPath();
            g.moveTo(icx - 74 * u, icy + k * 11 * u); g.lineTo(icx - 38 * u, icy + k * 11 * u);
            g.moveTo(icx + 38 * u, icy + k * 11 * u); g.lineTo(icx + 74 * u, icy + k * 11 * u);
            g.stroke();
          }
          // 跨窗发光指认连线：从原理图符号直指 PCB 上的主芯片真实坐标
          const [mx, my] = project(mainFp.x, mainFp.y, 0, tilt);
          g.strokeStyle = 'rgba(100,210,255,0.55)'; g.setLineDash([6 * u, 5 * u]);
          g.beginPath(); g.moveTo(sx + sw, icy); g.lineTo(mx, my); g.stroke(); g.setLineDash([]);
          FX.glowDot(mx, my, 24 * u, '#64d2ff', 0.5);
          g.restore();
        }
      }

      // 7. 画完一层的白金扫光柱
      if (sweepLayer) {
        const sx = vbox[0] + (vbox[2] - vbox[0]) * sweepP, col = layerColor[sweepLayer] || '#64d2ff';
        g.save(); g.globalCompositeOperation = 'lighter';
        const gr = g.createLinearGradient(sx - 36 * u, 0, sx + 36 * u, 0);
        gr.addColorStop(0, FX.rgba(col, 0)); gr.addColorStop(0.5, FX.rgba(col, 0.42)); gr.addColorStop(1, FX.rgba(col, 0));
        g.fillStyle = gr; g.fillRect(sx - 36 * u, vbox[1], 72 * u, vbox[3] - vbox[1]);
        g.strokeStyle = 'rgba(255,255,255,0.85)'; g.lineWidth = 2.2 * u;
        g.beginPath(); g.moveTo(sx, vbox[1]); g.lineTo(sx, vbox[3]); g.stroke();
        g.restore();
      }

      // 8. DRC 红色报错卡片玻璃碎裂（FX.shatter）
      if (drcEv && t >= drcEv.t - 0.45 && t < drcEv.t + 0.95) {
        const ks = FX.clamp((t - drcEv.t) / 0.78, 0, 1);
        const ccx = (vbox[0] + vbox[2]) * 0.5, ccy = (vbox[1] + vbox[3]) * 0.5;
        FX.shatter(drcCard, ccx, ccy, 360 * u, ks, { n: 7, spread: 280 * u, seed: 9 });
      }

      g.restore();
    }

    // 推进模糊残影：把开场 CLI 放大模糊推入板框
    if (t < tl.start + 0.1) {
      g.save();
      if (introOut > 0) {
        const z = 1 + 0.85 * introOut * introOut;
        g.translate(W / 2, H / 2); g.scale(z, z); g.translate(-W / 2, -H / 2);
        g.filter = `blur(${introOut * 10}px)`;
      }
      drawIntroCli(t, 1 - FX.ease(introOut));
      g.restore();
    }

    // 贯穿全片的漂浮金色/冰蓝微尘
    FX.dust(t, { n: 42, color: stage >= 2 ? '#ff6b4a' : (activeLayer ? layerColor[activeLayer] : '#e8b86a'), up: true });

    // ---------- 顶层 Apple Dark Mode 毛玻璃 HUD ----------
    const [pulse, isHeavy] = beatPulse(t);

    // 右侧（竖屏在下）图层通关卡片
    if (t >= tl.start - 0.1) {
      const rowH = 36 * u, headH = 44 * u;
      const px0 = portrait ? W * 0.06 : W * 0.80, px1 = portrait ? W * 0.94 : W * 0.96;
      const py0 = portrait ? H * 0.67 : H * 0.22;
      const colsL = portrait ? Math.min(4, Math.max(2, board.copper.length)) : 1;
      const rowsL = Math.ceil(board.copper.length / colsL);
      glassCard(px0, py0, px1 - px0, headH + rowsL * rowH + 14 * u, 22 * u);
      g.fillStyle = '#86868b'; g.font = `600 ${16 * u}px sans-serif`;
      g.fillText(tilt > 0.2 ? '图层列表 · 2.5D 层叠展开' : '图层列表', px0 + 18 * u, py0 + 28 * u);
      const colW = (px1 - px0 - 20 * u) / colsL;
      board.copper.forEach((lname, i) => {
        const ci = i % colsL, ri = Math.floor(i / colsL);
        const rx = px0 + 10 * u + ci * colW, ry = py0 + headH + ri * rowH;
        const col = layerColor[lname];
        let done = lastEvOfLayer[lname] !== undefined && curIdx >= lastEvOfLayer[lname];
        if (curIdx === lastEvOfLayer[lname] && curEv && (t - (curEv.t - anticipate)) < bd * 0.85) done = false;
        const isCur = lname === activeLayer;
        if (isCur) {
          g.fillStyle = FX.rgba(col, 0.20); g.strokeStyle = FX.rgba(col, 0.55); g.lineWidth = 1.2 * u;
          g.beginPath(); g.roundRect(rx, ry - 4 * u, colW - 6 * u, rowH - 6 * u, 10 * u); g.fill(); g.stroke();
        }
        g.fillStyle = col; g.fillRect(rx + 10 * u, ry + 6 * u, 11 * u, 11 * u);
        g.fillStyle = (isCur || done) ? '#f5f5f7' : '#86868b';
        g.font = `600 ${16 * u}px monospace`;
        g.fillText(lname, rx + 28 * u, ry + 17 * u);
        if (done) {
          const cx = rx + colW - 18 * u, cy = ry + 12 * u, r = 6 * u;
          g.strokeStyle = '#30d158'; g.lineWidth = 2.4 * u;
          g.beginPath(); g.moveTo(cx - r * 0.75, cy); g.lineTo(cx - r * 0.15, cy + r * 0.6); g.lineTo(cx + r * 0.85, cy - r * 0.55); g.stroke();
        }
      });
    }

    // 右上角悬念额度条（重拍 ×1.06 弹跳、跨色外圈爆闪、97% 故障抖动）
    if (opts.label !== '') {
      const k = 1 + (isHeavy ? 0.06 : 0.03) * pulse;
      const bw2 = 324 * u * k, bh2 = 82 * u * k;
      const bcx = W * (portrait ? 0.75 : 0.88), bcy = H * (portrait ? 0.085 : 0.105);
      const bx0 = bcx - bw2 * 0.5, by0 = bcy - bh2 * 0.5;
      const barCols = ['#30d158', '#ff9f0a', '#ff453a'];
      const bcol = barCols[Math.min(stage, 2)];
      if (colorFlash > 0) {
        g.save(); g.strokeStyle = FX.rgba(bcol, colorFlash); g.lineWidth = 4 * u;
        g.shadowColor = bcol; g.shadowBlur = 26 * u;
        g.beginPath(); g.roundRect(bx0 - 7 * u, by0 - 7 * u, bw2 + 14 * u, bh2 + 14 * u, 26 * u); g.stroke(); g.restore();
      }
      glassCard(bx0, by0, bw2, bh2, 22 * u, colorFlash > 0 ? bcol : 'rgba(255,255,255,0.14)');
      g.fillStyle = '#86868b'; g.font = `600 ${19 * u}px sans-serif`;
      g.fillText(opts.label || '用量', bx0 + 20 * u, by0 + 32 * u);
      const pct = `${Math.round(prog)}%`;
      g.fillStyle = '#f5f5f7'; g.font = `700 ${28 * u}px sans-serif`;
      g.textAlign = 'right'; g.fillText(pct, bx0 + bw2 - 20 * u, by0 + 34 * u); g.textAlign = 'left';
      const tx0 = bx0 + 20 * u, ty0 = by0 + bh2 - 22 * u, tw = bw2 - 40 * u, th = 9 * u;
      g.fillStyle = 'rgba(255,255,255,0.12)';
      g.beginPath(); g.roundRect(tx0, ty0, tw, th, th * 0.5); g.fill();
      g.fillStyle = colorFlash > 0.35 ? '#ffffff' : bcol;
      g.shadowColor = bcol; g.shadowBlur = 14 * u;
      g.beginPath(); g.roundRect(tx0, ty0, Math.max(th, tw * FX.clamp(prog / 100, 0, 1)), th, th * 0.5); g.fill();
      g.shadowBlur = 0;
    }

    // 右下角角色弹性反应卡（writing 奋笔疾书 → panic 额度爆红慌张 → smug 清零墨镜得意）
    if (t >= tl.start - 0.1) {
      const pose = (curEv && curEv.kind === 'drc') ? 'smug' : (stage >= 2 ? 'panic' : 'writing');
      const poseTxt = pose === 'smug' ? 'DRC 0 违规 · 得意' : (pose === 'panic' ? '额度告急 · 狂飙中' : '逐拍绘板中');
      const rx = portrait ? W * 0.78 : W * 0.88, ry = portrait ? H * 0.83 : H * 0.83;
      drawMascot(rx, ry, 86 * u, pose, activeLayer ? layerColor[activeLayer] : '#ff6b4a', t, pulse * (isHeavy ? 0.9 : 0.35));
      g.fillStyle = '#86868b'; g.font = `600 ${15 * u}px sans-serif`; g.textAlign = 'center';
      g.fillText(poseTxt, rx, ry + 24 * u); g.textAlign = 'left';
    }

    // 左上角章节名与屏幕短语（严守每镜大字简短不与字幕重复）
    const kindTitle = { place: '先摆零件', fanout: '主芯片千线扇出', route: '逐层辉光布线', via: '层间过孔阵列', plane: '2.5D 整面铜压入', pour: '信号层铺铜', drc: '规则检查清零' };
    const sub = curEv ? (kindTitle[curEv.kind] || '逐拍生成') : '序幕 · 任务下发';
    const ty = H * (portrait ? 0.062 : 0.055);
    g.fillStyle = '#ff9f0a'; g.fillRect(W * 0.044, ty, 4 * u, 56 * u);
    g.fillStyle = '#f5f5f7'; g.font = `700 ${28 * u}px sans-serif`;
    g.fillText(opts.title || `${board.copper.length} 层板 · 逐拍辉光生成`, W * 0.055, ty + 25 * u);
    g.fillStyle = '#ffb070'; g.font = `600 ${19 * u}px sans-serif`;
    g.fillText(sub, W * 0.055, ty + 52 * u);

    // 底部当前拍简短说明
    if (t >= tl.start - 0.05) {
      const cap = (curEv && curEv.kind === 'drc') ? '规则检查：违规 0 · 未连接 0 · 全部通过' : (curEv ? curEv.label : '');
      g.fillStyle = '#f5f5f7'; g.font = `600 ${21 * u}px sans-serif`; g.textAlign = 'center';
      g.fillText(cap, W * 0.5, H * (portrait ? 0.91 : 0.925)); g.textAlign = 'left';
    }

    // 结尾断乐 + FX.glitch 红蓝分色故障反转横幅
    const lastT = tl.events.length ? tl.events[tl.events.length - 1].t : tl.start;
    if (opts.ending && t >= lastT + tl.beat_dur * 2) {
      const dt = t - (lastT + tl.beat_dur * 2);
      const fade = FX.clamp(dt / Math.max(0.15, tl.beat_dur * 0.45), 0, 1);
      g.fillStyle = `rgba(5,6,10,${0.62 * fade})`; g.fillRect(0, 0, W, H);
      const amt = Math.max(0.12, 0.85 * Math.exp(-dt * 2.6));
      FX.glitch(opts.ending, W * 0.5, H * 0.5, t, amt, { size: 68 * u, weight: 900, color: '#ff453a', glow: 'rgba(255,69,58,0.65)', alpha: fade });
    }

    FX.vignette(0.58);
    FX.grain(t, 0.045);
  }

  // ---------- 录制接口（兼容 explainer-web/scripts/record.py）与浏览器交互预览 ----------
  const D = tl.end;
  window.FILM_DURATION = D;
  window.frameAt = (sec, q) => {
    renderAt(FX.clamp(sec, 0, Math.max(0, D - 0.001)));
    return cv.toDataURL('image/jpeg', q || 0.94);
  };

  const btn = document.getElementById('play'), scrub = document.getElementById('scrub'), clock = document.getElementById('clock');
  const audio = opts.audio ? new Audio(opts.audio) : null;
  let cur = 0, playing = false, t0 = 0;
  function show(sec) {
    cur = FX.clamp(sec, 0, D);
    renderAt(cur);
    if (scrub) scrub.value = Math.round((cur / Math.max(0.01, D)) * 1000);
    if (clock) clock.textContent = `${cur.toFixed(2)} / ${D.toFixed(2)}s`;
  }
  function tick(now) {
    if (playing) {
      const stopAt = (opts.ending && tl.events.length) ? (tl.events[tl.events.length - 1].t + tl.beat_dur * 2) : D;
      if (audio && cur >= stopAt && !audio.paused) audio.pause();
      const next = (audio && !audio.paused && audio.currentTime > 0 && cur < stopAt) ? audio.currentTime : (now - t0) / 1000;
      if (next >= D) { show(D); playing = false; if (audio) audio.pause(); if (btn) btn.textContent = '▶ 播放'; }
      else show(next);
    }
    requestAnimationFrame(tick);
  }
  if (btn) btn.onclick = () => {
    if (playing) { playing = false; if (audio) audio.pause(); btn.textContent = '▶ 播放'; return; }
    if (cur >= D - 0.05) cur = 0;
    t0 = performance.now() - cur * 1000; playing = true; btn.textContent = '❚❚ 暂停';
    if (audio) { audio.currentTime = cur; audio.play().catch(() => {}); }
  };
  if (scrub) scrub.oninput = () => { playing = false; if (audio) audio.pause(); if (btn) btn.textContent = '▶ 播放'; show((+scrub.value / 1000) * D); };

  show(0);
  window.READY = true;
  if (!location.search.includes('record')) requestAnimationFrame(tick);
})();
