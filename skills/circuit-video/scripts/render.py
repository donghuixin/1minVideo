#!/usr/bin/env python3
"""按逐拍时间表把 KiCad 板子渲染成抽帧拼图、动图或卡点样片。每一帧只依赖时间 t。

  python3 render.py sheet 板子.kicad_pcb timeline.json 输出.jpg [--beats 0,4,16,24] [--cols 4] [--size 1280,720]
  python3 render.py gif   板子.kicad_pcb timeline.json 输出.gif [--fps 10] [--size 720,405] [--start 0] [--end 18]
  python3 render.py video 板子.kicad_pcb timeline.json 输出.mp4 [--audio 歌.wav] [--fps 30] [--size 1920,1080]

横屏（1920,1080）和竖屏（1080,1920）都能排。公用可选参数：
  --anticipate 0.08  动作提前几秒起跳，让落地帧正对拍点
  --label 额度        右上角悬念条标题（传空串关闭）
  --ending "额度 5 小时后重置"  结尾反转横幅（传空串关闭）
"""
import argparse, json, math, os, shutil, subprocess, sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_events  # noqa: E402


def find_ffmpeg():
    exe = os.environ.get('FFMPEG', 'ffmpeg')
    if shutil.which(exe) or os.path.exists(exe):
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return exe


FFMPEG = find_ffmpeg()

LAYER_COLORS = [
    (255, 107, 74),   # F.Cu   珊瑚橙
    (56, 189, 248),   # In     电光青
    (251, 191, 36),   # In     琥珀黄
    (167, 139, 250),  # In     紫
    (46, 196, 182),   # In     青绿
    (244, 114, 182),  # In     粉
    (163, 230, 53),   # In     黄绿
    (79, 140, 255),   # B.Cu   皇家蓝
]

KIND_TITLE = {
    'place': '先摆零件', 'fanout': '主芯片扇出', 'route': '逐层布线',
    'via': '打过孔', 'plane': '整面铜压暗', 'pour': '信号层铺铜', 'drc': '规则检查',
}

# 15 格宽像素小怪兽：H=帽子，B=身体，E=眼睛
SPRITE = [
    '....HHHHHHH....',
    '..HHHHHHHHHHH..',
    '...BBBBBBBBB...',
    '..BBBBBBBBBBB..',
    '..BBBEBBBEBBB..',
    '..BBBBBBBBBBB..',
    '.BBBBBBBBBBBBB.',
    '..BBBBBBBBBBB..',
    '...BB.BBB.BB...',
    '...BB.....BB...',
]

FONT_CANDIDATES = [
    '/System/Library/Fonts/Hiragino Sans GB.ttc',
    '/System/Library/Fonts/STHeiti Medium.ttc',
    '/System/Library/Fonts/Supplemental/Arial Unicode.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
    '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
    'C:/Windows/Fonts/msyhbd.ttc',
    'C:/Windows/Fonts/msyh.ttc',
]
_FONTS = {}


def get_font(px):
    px = max(11, int(round(px)))
    if px in _FONTS:
        return _FONTS[px]
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                _FONTS[px] = ImageFont.truetype(p, px)
                return _FONTS[px]
            except OSError:
                pass
    _FONTS[px] = ImageFont.load_default()
    return _FONTS[px]


def text_size(draw, text, font):
    if hasattr(draw, 'textbbox'):
        b = draw.textbbox((0, 0), text, font=font)
        return b[2] - b[0], b[3] - b[1]
    return draw.textsize(text, font=font)


def scale_rgb(rgb, k, alpha=None):
    c = tuple(max(0, min(255, int(round(v * k)))) for v in rgb[:3])
    return c + ((alpha,) if alpha is not None else ())


def mix_rgb(bg, fg, a):
    return tuple(int(round(bg[i] * (1 - a) + fg[i] * a)) for i in range(3))


def draw_check(draw, cx, cy, r, color=(48, 209, 88), width=2):
    """几何绘制勾选符号，避免部分中文字体缺 U+2713 显示成方框。"""
    p1 = (cx - r * 0.75, cy + r * 0.05)
    p2 = (cx - r * 0.18, cy + r * 0.62)
    p3 = (cx + r * 0.82, cy - r * 0.55)
    draw.line([p1, p2, p3], fill=color, width=max(2, int(round(width))))


def layer_palette(copper):
    pal = {}
    n = len(copper)
    for i, name in enumerate(copper):
        if name == 'F.Cu':
            pal[name] = LAYER_COLORS[0]
        elif name == 'B.Cu':
            pal[name] = LAYER_COLORS[-1]
        else:
            pal[name] = LAYER_COLORS[1 + (i % (len(LAYER_COLORS) - 2))] if n > 1 else LAYER_COLORS[0]
    return pal


def make_scene(board, tl):
    x0, y0, x1, y1 = pcb_events.bounds(board)
    pad = max(x1 - x0, y1 - y0) * 0.06 + 1.0
    last_ev_of_layer = {}
    for idx, e in enumerate(tl['events']):
        if e.get('layer'):
            last_ev_of_layer[e['layer']] = idx
        for it in e.get('items', []):
            k, s = it.split(':')
            j = int(s)
            if k == 'seg':
                last_ev_of_layer[board['segments'][j]['layer']] = idx
            elif k == 'zone':
                last_ev_of_layer[board['zones'][j]['layer']] = idx
    return dict(board=board, tl=tl, bbox=(x0 - pad, y0 - pad, x1 + pad, y1 + pad),
                pal=layer_palette(board['copper']), last_ev=last_ev_of_layer)


def mapper(bbox, box):
    x0, y0, x1, y1 = bbox
    bx0, by0, bx1, by1 = box
    bw, bh = max(1e-3, x1 - x0), max(1e-3, y1 - y0)
    s = min((bx1 - bx0) / bw, (by1 - by0) / bh)
    ox = bx0 + ((bx1 - bx0) - bw * s) * 0.5
    oy = by0 + ((by1 - by0) - bh * s) * 0.5
    return (lambda x, y: (ox + (x - x0) * s, oy + (y - y0) * s)), s


def draw_mascot(overlay_draw, cx, cy, cell, hat_rgb, jump=0.0):
    body = (224, 148, 108, 255)
    eye = (20, 24, 36, 255)
    hat = hat_rgb + (255,)
    sx, sy = 1.0 - 0.08 * jump, 1.0 + 0.10 * jump
    cw, ch = cell * sx, cell * sy
    w, h = 15 * cw, len(SPRITE) * ch
    x0 = cx - w * 0.5
    y0 = cy - h - jump * cell * 3.2
    sw = w * (0.72 - 0.18 * jump)
    overlay_draw.ellipse((cx - sw * 0.5, cy - cell * 0.7, cx + sw * 0.5, cy + cell * 0.7), fill=(0, 0, 0, 110))
    for r, row in enumerate(SPRITE):
        for c, ch_code in enumerate(row):
            if ch_code == '.':
                continue
            col = hat if ch_code == 'H' else (eye if ch_code == 'E' else body)
            px0, py0 = x0 + c * cw, y0 + r * ch
            overlay_draw.rectangle((px0, py0, px0 + cw + 0.4, py0 + ch + 0.4), fill=col)


def beat_pulse(tl, t):
    beats, heavy = tl['beats'], tl['heavy']
    bd = max(0.2, tl['beat_dur'])
    best, is_h = 0.0, False
    for b, h in zip(beats, heavy):
        dt = t - b
        if 0 <= dt < bd * 0.7:
            v = math.exp(-dt / (bd * 0.18))
            if v > best:
                best, is_h = v, h
    return best, is_h


def item_center(board, item):
    k, s = item.split(':')
    j = int(s)
    if k == 'fp':
        f = board['footprints'][j]; return f['x'], f['y']
    if k == 'seg':
        sg = board['segments'][j]; return (sg['a'][0] + sg['b'][0]) * 0.5, (sg['a'][1] + sg['b'][1]) * 0.5
    if k == 'via':
        v = board['vias'][j]; return v['x'], v['y']
    z = board['zones'][j]
    pts = z['pts'] or [(0, 0)]
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def draw_frame(scene, t, size=(1920, 1080), anticipate=0.08, label='额度', ending='额度 5 小时后重置'):
    W, H = size
    portrait = H > W
    u = (W / 1080.0) if portrait else (H / 1080.0)
    board, tl, pal = scene['board'], scene['tl'], scene['pal']
    img = Image.new('RGBA', (W, H), (11, 14, 23, 255))
    d = ImageDraw.Draw(img)

    # 背景网格
    step = max(22, int(round(48 * u)))
    for gx in range(0, W, step):
        d.line([(gx, 0), (gx, H)], fill=(19, 25, 40, 255), width=1)
    for gy in range(0, H, step):
        d.line([(0, gy), (W, gy)], fill=(19, 25, 40, 255), width=1)

    if portrait:
        vbox = (int(W * 0.05), int(H * 0.18), int(W * 0.95), int(H * 0.64))
    else:
        vbox = (int(W * 0.05), int(H * 0.14), int(W * 0.77), int(H * 0.85))
    to_px, sc = mapper(scene['bbox'], vbox)
    bd = max(0.22, tl['beat_dur'] * 0.85)

    # 统计当前已触发和正在进行的事件
    fp_state, seg_state, via_state, zone_state = {}, {}, {}, {}
    cur_ev, cur_idx, active_layer = None, -1, None
    prog = float(tl['progress'][0])
    stage = 0
    color_flash = 0.0
    sweep_layer, sweep_p = None, 0.0

    for idx, e in enumerate(tl['events']):
        t0 = e['t'] - anticipate
        if t < t0:
            break
        p = min(1.0, max(0.0, (t - t0) / bd))
        pe = 1.0 - (1.0 - p) ** 3
        cur_ev, cur_idx = e, idx
        if e.get('layer'):
            active_layer = e['layer']
        elif e['kind'] in ('drc', 'via', 'fanout'):
            active_layer = None
        prog = e['progress_from'] + (e['progress_to'] - e['progress_from']) * pe
        stage = e['stage']
        if e.get('color_change') and 0 <= t - e['t'] < bd:
            color_flash = max(color_flash, 1.0 - (t - e['t']) / bd)
        if e.get('layer') and scene['last_ev'].get(e['layer']) == idx and 0.55 <= p < 1.0:
            sweep_layer, sweep_p = e['layer'], (p - 0.55) / 0.45
        for it in e.get('items', []):
            k, s = it.split(':')
            j = int(s)
            if k == 'fp':
                fp_state[j] = pe
            elif k == 'seg':
                seg_state[j] = pe
            elif k == 'via':
                via_state[j] = pe
            elif k == 'zone':
                zone_state[j] = pe

    # 1. 铺铜 / 整面铜（底层半透明叠加）
    if zone_state:
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for j, p in zone_state.items():
            z = board['zones'][j]
            if len(z['pts']) < 3:
                continue
            col = pal.get(z['layer'], (46, 196, 182))
            bright = 1.0 if (active_layer == z['layer']) else 0.55
            alpha = int(round((50 if active_layer == z['layer'] else 22) * p))
            pts = [to_px(x, y) for x, y in z['pts']]
            od.polygon(pts, fill=scale_rgb(col, bright, alpha), outline=scale_rgb(col, bright, min(130, alpha * 2)))
        img = Image.alpha_composite(img, ov)
        d = ImageDraw.Draw(img)

    # 2. 板框
    ew = max(2, int(round(2.4 * u)))
    drc_done = bool(cur_ev and cur_ev['kind'] == 'drc')
    edge_col = (48, 209, 88, 255) if drc_done else (72, 98, 154, 255)
    for a, b in board['edges']:
        d.line([to_px(*a), to_px(*b)], fill=edge_col, width=ew)

    # 3. 走线：已完成的其他层压暗，当前层（或收尾全览时全部层）高亮 + 辉光 + 线头亮点
    if seg_state:
        glow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        tips = []
        for pass_active in (False, True):
            for j, p in seg_state.items():
                sg = board['segments'][j]
                is_act = (active_layer is None) or (sg['layer'] == active_layer) or (p < 1.0)
                if is_act != pass_active:
                    continue
                col = pal.get(sg['layer'], (56, 189, 248))
                ax, ay = to_px(*sg['a'])
                bx, by = to_px(*sg['b'])
                if p < 1.0:
                    bx, by = ax + (bx - ax) * p, ay + (by - ay) * p
                    tips.append((bx, by, col))
                w = max(1, int(round(max(1.3 * u, sg['w'] * sc))))
                if is_act:
                    gd.line([(ax, ay), (bx, by)], fill=col + (68,), width=w + max(3, int(round(4 * u))))
                    gd.line([(ax, ay), (bx, by)], fill=scale_rgb(col, 1.08, 245), width=w)
                else:
                    gd.line([(ax, ay), (bx, by)], fill=scale_rgb(col, 0.38, 180), width=w)
        for tx, ty, col in tips:
            r = max(2.5, 4.5 * u)
            gd.ellipse((tx - r * 1.6, ty - r * 1.6, tx + r * 1.6, ty + r * 1.6), fill=col + (125,))
            gd.ellipse((tx - r * 0.8, ty - r * 0.8, tx + r * 0.8, ty + r * 0.8), fill=(255, 250, 235, 255))
        img = Image.alpha_composite(img, glow)
        d = ImageDraw.Draw(img)

    # 4. 过孔
    for j, p in via_state.items():
        v = board['vias'][j]
        vx, vy = to_px(v['x'], v['y'])
        r = max(2.0, v['d'] * sc * 0.5) * (0.6 + 0.4 * p)
        d.ellipse((vx - r, vy - r, vx + r, vy + r), fill=(234, 179, 8, 255))
        ir = max(0.8, r * 0.45)
        d.ellipse((vx - ir, vy - ir, vx + ir, vy + ir), fill=(11, 14, 23, 255))

    # 5. 器件、真实焊盘与小怪兽
    fx_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fx_layer)
    for j, p in fp_state.items():
        f = board['footprints'][j]
        dy = (1.0 - p) * 14.0 * u
        dim = 0.58 if (active_layer and active_layer != f['layer'] and p >= 1.0 and seg_state) else 1.0
        if len(f['pads']) >= 6:
            xs = [q['x'] - q['w'] * 0.6 for q in f['pads']] + [q['x'] + q['w'] * 0.6 for q in f['pads']]
            ys = [q['y'] - q['h'] * 0.6 for q in f['pads']] + [q['y'] + q['h'] * 0.6 for q in f['pads']]
            p0, p1 = to_px(min(xs), min(ys)), to_px(max(xs), max(ys))
            fd.rectangle((p0[0], p0[1] - dy, p1[0], p1[1] - dy),
                         fill=(22, 29, 46, 215), outline=scale_rgb((92, 118, 176), dim, 225), width=max(1, int(round(1.4 * u))))
        pad_col = scale_rgb((228, 180, 118), dim, 242)
        for q in f['pads']:
            px, py = to_px(q['x'], q['y'])
            pw, ph = max(1.5, q['w'] * sc * 0.5), max(1.5, q['h'] * sc * 0.5)
            fd.rectangle((px - pw, py - ph - dy, px + pw, py + ph - dy), fill=pad_col)
        if p < 1.0:
            fx, fy = to_px(f['x'], f['y'])
            rr = (10 + 26 * p) * u
            fd.ellipse((fx - rr, fy - rr, fx + rr, fy + rr),
                       outline=(255, 214, 130, int(round(220 * (1.0 - p)))), width=max(2, int(round(2.2 * u))))

    if sweep_layer:
        sx = int(vbox[0] + (vbox[2] - vbox[0]) * sweep_p)
        sw = max(8, int(26 * u))
        scol = pal.get(sweep_layer, (56, 189, 248))
        fd.rectangle((sx - sw, vbox[1], sx + sw, vbox[3]), fill=scol + (55,))
        fd.line([(sx, vbox[1]), (sx, vbox[3])], fill=(255, 255, 255, 195), width=max(2, int(2 * u)))

    # 6. 像素小怪兽分身
    pulse, is_heavy = beat_pulse(tl, t)
    x0, y0, x1, y1 = pcb_events.bounds(board)
    spots = [(x0 + (x1 - x0) * rx, y0 + (y1 - y0) * ry) for rx, ry in ((0.24, 0.26), (0.76, 0.26), (0.24, 0.76), (0.76, 0.76))]
    hats = [pal[l] for l in board['copper']] or [(255, 107, 74)]
    focus = None
    if cur_ev and cur_ev.get('items'):
        pts = [item_center(board, it) for it in cur_ev['items'][:24]]
        focus = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    nearest = min(range(len(spots)), key=lambda i: math.hypot(spots[i][0] - focus[0], spots[i][1] - focus[1])) if focus else 0
    cell = max(1.8, 3.0 * u)
    for i, sp in enumerate(spots):
        mx, my = to_px(*sp)
        jmp = pulse * (1.0 if (i == nearest or is_heavy) else 0.35)
        draw_mascot(fd, mx, my, cell, hats[i % len(hats)], jmp)

    img = Image.alpha_composite(img, fx_layer)
    d = ImageDraw.Draw(img)

    # 7. 图层列表（画完打勾）
    f_title = get_font(28 * u)
    f_sub = get_font(20 * u)
    f_small = get_font(17 * u)
    f_big = get_font(36 * u)
    _, sh = text_size(d, '图层', f_small)
    row_h = max(sh + 10, int(round(34 * u)))
    head_h = max(sh + 18, int(round(44 * u)))
    card_bg = (20, 25, 38)
    if portrait:
        px0, py0, px1 = int(W * 0.06), int(H * 0.68), int(W * 0.94)
        cols_l = 2 if len(board['copper']) > 4 else max(1, min(4, len(board['copper'])))
        rows_l = (len(board['copper']) + cols_l - 1) // cols_l
        ph = head_h + row_h * rows_l + int(12 * u)
    else:
        px0, py0, px1 = int(W * 0.80), int(H * 0.22), int(W * 0.96)
        cols_l = 1
        ph = head_h + row_h * len(board['copper']) + int(14 * u)
    d.rounded_rectangle((px0, py0, px1, py0 + ph), radius=max(8, int(14 * u)),
                        fill=card_bg + (255,), outline=(52, 66, 98, 255), width=1)
    d.text((px0 + max(10, int(16 * u)), py0 + max(6, int(12 * u))), '图层列表', font=f_small, fill=(148, 163, 184, 255))
    col_w = (px1 - px0 - max(12, int(16 * u))) // cols_l
    for i, lname in enumerate(board['copper']):
        ci, ri = i % cols_l, i // cols_l
        rx = px0 + max(6, int(8 * u)) + ci * col_w
        ry = py0 + head_h + ri * row_h
        col = pal[lname]
        done = lname in scene['last_ev'] and cur_idx >= scene['last_ev'][lname]
        if cur_idx == scene['last_ev'].get(lname) and cur_ev and (t - (cur_ev['t'] - anticipate)) < bd * 0.85:
            done = False
        is_cur = (lname == active_layer)
        if is_cur:
            hi = mix_rgb(card_bg, col, 0.24)
            d.rounded_rectangle((rx, ry - 2, rx + col_w - 4, ry + row_h - 6),
                                radius=max(4, int(6 * u)), fill=hi + (255,), outline=mix_rgb(card_bg, col, 0.55) + (255,), width=1)
        sq = max(7, int(11 * u))
        sy0 = ry + (row_h - 6 - sq) // 2
        d.rectangle((rx + max(6, int(10 * u)), sy0, rx + max(6, int(10 * u)) + sq, sy0 + sq), fill=col + (255,))
        tcol = (245, 247, 250, 255) if (is_cur or done) else (120, 132, 156, 255)
        d.text((rx + max(6, int(10 * u)) + sq + max(6, int(8 * u)), ry + max(0, (row_h - 8 - sh) // 2)), lname, font=f_small, fill=tcol)
        if done:
            draw_check(d, rx + col_w - max(14, int(18 * u)), ry + (row_h - 6) * 0.5, max(5.0, 6.5 * u),
                       color=(48, 209, 88, 255), width=max(2, 2.2 * u))

    # 8. 右上角悬念 / 额度条（重拍 ×1.06，轻拍 ×1.03，跨色外圈亮 + 条闪白）
    if label:
        amp = 0.06 if is_heavy else 0.03
        k = 1.0 + amp * pulse
        bw, bh = max(120, int(320 * u * k)), max(34, int(76 * u * k))
        bcx = int(W * (0.76 if portrait else 0.88))
        bcy = int(H * (0.085 if portrait else 0.105))
        bx0, by0, bx1, by1 = bcx - bw // 2, bcy - bh // 2, bcx + bw // 2, bcy + bh // 2
        bar_cols = [(48, 209, 88), (255, 159, 10), (255, 69, 58)]
        bcol = bar_cols[min(stage, len(bar_cols) - 1)]
        if color_flash > 0:
            rr = max(4, int(7 * u))
            ring = mix_rgb((11, 14, 23), bcol, min(1.0, color_flash * 1.1))
            d.rounded_rectangle((bx0 - rr, by0 - rr, bx1 + rr, by1 + rr), radius=max(10, int(21 * u)),
                                outline=ring + (255,), width=max(2, int(3.5 * u)))
        d.rounded_rectangle((bx0, by0, bx1, by1), radius=max(8, int(16 * u)), fill=(236, 239, 246, 255))
        pad_x = max(8, int(18 * u))
        d.text((bx0 + pad_x, by0 + max(4, int(10 * u))), label, font=f_sub, fill=(45, 52, 68, 255))
        pct_txt = f'{int(round(prog))}%'
        tw, _ = text_size(d, pct_txt, f_title)
        d.text((bx1 - tw - pad_x, by0 + max(2, int(6 * u))), pct_txt, font=f_title, fill=(20, 24, 36, 255))
        bar_h = max(5, int(10 * u))
        tx0, ty1 = bx0 + pad_x, by1 - max(5, int(10 * u))
        tx1, ty0 = bx1 - pad_x, ty1 - bar_h
        d.rounded_rectangle((tx0, ty0, tx1, ty1), radius=max(3, bar_h // 2), fill=(206, 212, 224, 255))
        fw = int((tx1 - tx0) * max(0.03, min(1.0, prog / 100.0)))
        fill_col = mix_rgb(bcol, (255, 255, 255), color_flash * 0.75) + (255,)
        d.rounded_rectangle((tx0, ty0, tx0 + fw, ty1), radius=max(3, bar_h // 2), fill=fill_col)

    # 9. 左上角步骤标题、左下角层号、底部当前拍说明
    step_sub = KIND_TITLE.get(cur_ev['kind'], '准备开画') if cur_ev else '开头 · 立规则'
    tx_l = int(W * 0.055)
    ty_t = int(H * (0.062 if portrait else 0.052))
    _, th_t = text_size(d, '层', f_title)
    _, th_s = text_size(d, '层', f_sub)
    d.rectangle((int(W * 0.043), ty_t + 2, int(W * 0.043) + max(3, int(4 * u)), ty_t + th_t + th_s + max(6, int(10 * u))),
                fill=(255, 159, 10, 255))
    d.text((tx_l, ty_t), f'{len(board["copper"])} 层板逐拍生成', font=f_title, fill=(245, 247, 250, 255))
    d.text((tx_l, ty_t + th_t + max(4, int(6 * u))), step_sub, font=f_sub, fill=(255, 184, 77, 255))

    if active_layer:
        sig = tl.get('signal', [])
        tag = f'{active_layer}  {sig.index(active_layer) + 1}/{len(sig)}' if active_layer in sig else f'{active_layer}  整面铜'
        lx = int(W * 0.055)
        ly = int(H * (0.645 if portrait else 0.868))
        sq = max(8, int(13 * u))
        d.rectangle((lx, ly + max(2, (th_s - sq) // 2), lx + sq, ly + max(2, (th_s - sq) // 2) + sq), fill=pal[active_layer] + (255,))
        d.text((lx + sq + max(6, int(10 * u)), ly), tag, font=f_sub, fill=(230, 236, 245, 255))

    caption = cur_ev['label'] if cur_ev else f'任务：从零画完 {len(board["copper"])} 层板（主芯片 {tl.get("main") or "U1"}）'
    if drc_done:
        caption = '规则检查：违规 0 · 未连接 0 · 全部通过'
    cw, _ = text_size(d, caption, f_sub)
    cy_cap = int(H * (0.88 if portrait else 0.915))
    d.text(((W - cw) // 2, cy_cap), caption, font=f_sub, fill=(245, 247, 250, 255))

    # 10. 结尾反转横幅
    last_t = tl['events'][-1]['t'] if tl['events'] else tl['start']
    if ending and t >= last_t + tl['beat_dur'] * 2.0:
        fade = min(1.0, (t - (last_t + tl['beat_dur'] * 2.0)) / max(0.15, tl['beat_dur'] * 0.5))
        card = Image.new('RGBA', (W, H), (8, 10, 16, int(125 * fade)))
        cd = ImageDraw.Draw(card)
        tw, th = text_size(cd, ending, f_big)
        pw, ph = tw + max(32, int(76 * u)), th + max(20, int(42 * u))
        ccx = (vbox[0] + vbox[2]) // 2
        ccy = (vbox[1] + vbox[3]) // 2
        cx0, cy0 = ccx - pw // 2, ccy - ph // 2
        cd.rounded_rectangle((cx0, cy0, cx0 + pw, cy0 + ph), radius=max(10, int(18 * u)),
                             fill=(190, 38, 32, int(245 * fade)), outline=(255, 155, 145, int(230 * fade)), width=max(2, int(2.5 * u)))
        cd.text((ccx - tw // 2, ccy - th // 2 - int(2 * u)), ending, font=f_big, fill=(255, 250, 248, int(255 * fade)))
        img = Image.alpha_composite(img, card)

    return img.convert('RGB')


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def auto_beats(tl, limit=12):
    picks = [0]
    seen_kind = set()
    for e in tl['events']:
        if e['weight'] == 'heavy' or e.get('color_change') or e['kind'] not in seen_kind:
            picks.append(e['beat'])
            seen_kind.add(e['kind'])
    end_beat = min(len(tl['beats']) - 1, (tl['events'][-1]['beat'] + 3) if tl['events'] else 0)
    if end_beat not in picks:
        picks.append(end_beat)
    picks = sorted(set(picks))
    if len(picks) > limit:
        idx = [round(i * (len(picks) - 1) / (limit - 1)) for i in range(limit)]
        picks = [picks[i] for i in idx]
    return picks


def render_sheet(pcb, tl_path, out, beat_ids=None, cols=4, size=(1280, 720), anticipate=0.08,
                 label='额度', ending='额度 5 小时后重置'):
    board = pcb_events.load(pcb)
    tl = load_json(tl_path)
    scene = make_scene(board, tl)
    beat_ids = beat_ids if beat_ids is not None else auto_beats(tl)
    cw, ch = size
    rows = (len(beat_ids) + cols - 1) // cols
    sheet = Image.new('RGB', (cw * cols, ch * rows), (8, 10, 16))
    font = get_font(max(13, min(cw, ch) * 0.034))
    bd = tl['beat_dur']
    for k, b in enumerate(beat_ids):
        bt = tl['beats'][b] if b < len(tl['beats']) else (tl['beats'][-1] + (b - len(tl['beats']) + 1) * bd)
        im = draw_frame(scene, bt + bd * 0.45, size=size, anticipate=anticipate, label=label, ending=ending)
        d = ImageDraw.Draw(im)
        tag = f'拍 {b} · {bt:.2f}s'
        tw, th = text_size(d, tag, font)
        d.rectangle((8, ch - th - 14, 20 + tw, ch - 6), fill=(11, 14, 23))
        d.text((14, ch - th - 11), tag, font=font, fill=(180, 194, 218))
        sheet.paste(im, ((k % cols) * cw, (k // cols) * ch))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sheet.save(out, quality=90)
    return beat_ids


def render_gif(pcb, tl_path, out, fps=10, size=(720, 405), start=0.0, end=None, anticipate=0.08,
               label='额度', ending='额度 5 小时后重置'):
    board = pcb_events.load(pcb)
    tl = load_json(tl_path)
    scene = make_scene(board, tl)
    end = tl['end'] if end is None else min(end, tl['end'])
    n = max(1, int(round((end - start) * fps)))
    frames = [draw_frame(scene, start + i / fps, size=size, anticipate=anticipate, label=label, ending=ending)
              for i in range(n)]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=int(round(1000 / fps)), loop=0, optimize=True)
    return n


def render_video(pcb, tl_path, out, audio=None, fps=30, size=(1920, 1080), anticipate=0.08,
                 label='额度', ending='额度 5 小时后重置'):
    ff = find_ffmpeg()
    if not shutil.which(ff) and not os.path.exists(ff):
        raise SystemExit(f'找不到 FFmpeg（{ff}）。安装 ffmpeg、pip install imageio-ffmpeg，或设 FFMPEG=/path/to/ffmpeg；也可先用 sheet / gif 检查画面。')
    W, H = size
    if W % 2 or H % 2:
        raise ValueError('yuv420p 要求宽高为偶数')
    board = pcb_events.load(pcb)
    tl = load_json(tl_path)
    scene = make_scene(board, tl)
    dur = tl['end']
    n = max(1, int(round(dur * fps)))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    cmd = [ff, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-']
    if audio:
        stop = (tl['events'][-1]['t'] + tl['beat_dur'] * 2.0) if (ending and tl['events']) else dur
        cmd += ['-i', audio, '-af', f'afade=t=out:st={max(0.0, stop - 0.08):.3f}:d=0.08,apad', '-t', f'{dur:.3f}',
                '-c:a', 'aac', '-b:a', '192k']
    cmd += ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n):
            frame = draw_frame(scene, i / fps, size=size, anticipate=anticipate, label=label, ending=ending)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    if proc.wait() != 0:
        raise RuntimeError('FFmpeg 编码失败')
    return n


def parse_size(s):
    w, h = (int(v) for v in s.split(','))
    return (w, h)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('sheet', 'gif', 'video'):
        p = sub.add_parser(name)
        p.add_argument('pcb'); p.add_argument('timeline'); p.add_argument('out')
        p.add_argument('--anticipate', type=float, default=0.08)
        p.add_argument('--label', default='额度')
        p.add_argument('--ending', default='额度 5 小时后重置')
        if name == 'sheet':
            p.add_argument('--beats', help='逗号分隔的拍号，省略时自动挑关键拍')
            p.add_argument('--cols', type=int, default=4)
            p.add_argument('--size', default='960,540')
        elif name == 'gif':
            p.add_argument('--fps', type=int, default=10)
            p.add_argument('--size', default='720,405')
            p.add_argument('--start', type=float, default=0.0)
            p.add_argument('--end', type=float)
        else:
            p.add_argument('--audio')
            p.add_argument('--fps', type=int, default=30)
            p.add_argument('--size', default='1920,1080')
    a = ap.parse_args()
    sz = parse_size(a.size)
    if a.cmd == 'sheet':
        bids = [int(v) for v in a.beats.split(',') if v] if a.beats else None
        used = render_sheet(a.pcb, a.timeline, a.out, bids, a.cols, sz, a.anticipate, a.label, a.ending)
        print(f'抽帧 {len(used)} 拍（{",".join(map(str, used))}）→ {a.out}')
    elif a.cmd == 'gif':
        n = render_gif(a.pcb, a.timeline, a.out, a.fps, sz, a.start, a.end, a.anticipate, a.label, a.ending)
        print(f'动图 {n} 帧 → {a.out}')
    else:
        n = render_video(a.pcb, a.timeline, a.out, a.audio, a.fps, sz, a.anticipate, a.label, a.ending)
        print(f'视频 {n} 帧 → {a.out}')


if __name__ == '__main__':
    main()
