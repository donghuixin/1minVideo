#!/usr/bin/env python3
"""读 KiCad 板子文件，拆成按工程顺序排列的动画事件。不需要安装 KiCad。

  python3 pcb_events.py info   板子.kicad_pcb
  python3 pcb_events.py events 板子.kicad_pcb events.json [--main U1] [--batch 40] [--fanout 3.0] [--chip-batch 6]

事件顺序：主芯片落地 → 接口与电源器件 → 其他芯片 → 小件分批 → 主芯片扇出 → 信号层逐层走线
（层内离主芯片近的先出）→ 过孔 → 整面铜（平面层、信号层铺铜）→ 规则检查。
每个事件：{id, kind, label, layer, weight: heavy|light, work, items: ["fp:3", "seg:17", ...]}。
heavy 事件只排在重拍上（beats.py plan）。
"""
import argparse, json, math, re, sys

TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


def parse_sexpr(text):
    stack, cur = [], []
    for tok in TOKEN.findall(text):
        if tok == '(':
            stack.append(cur); cur = []
        elif tok == ')':
            done = cur; cur = stack.pop(); cur.append(done)
        else:
            cur.append(tok[1:-1].replace('\\"', '"') if tok.startswith('"') else tok)
    return cur[0] if cur else []


def child(node, name):
    for c in node:
        if isinstance(c, list) and c and c[0] == name:
            return c
    return None


def children(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def xy(node, name):
    c = child(node, name)
    return (float(c[1]), float(c[2])) if c else None


def layer_key(name):
    if name == 'F.Cu':
        return (0, 0)
    if name == 'B.Cu':
        return (2, 0)
    m = re.match(r'In(\d+)\.Cu', name)
    return (1, int(m.group(1)) if m else 99)


def rotate(x, y, deg):
    """KiCad 的角度是逆时针、Y 轴向下。"""
    a = math.radians(deg)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def load(path):
    with open(path, encoding='utf-8') as f:
        root = parse_sexpr(f.read())
    copper = []
    lay = child(root, 'layers')
    for c in (lay or [])[1:]:
        if isinstance(c, list) and len(c) > 1 and str(c[1]).endswith('.Cu'):
            copper.append(c[1])
    fps, segs, vias, zones, edges = [], [], [], [], []
    for node in root[1:]:
        if not isinstance(node, list) or not node:
            continue
        kind = node[0]
        if kind in ('footprint', 'module'):
            at = child(node, 'at')
            fx, fy = float(at[1]), float(at[2])
            rot = float(at[3]) if len(at) > 3 else 0.0
            ref = ''
            for p in children(node, 'property'):
                if len(p) > 2 and p[1] == 'Reference':
                    ref = p[2]
            for t in children(node, 'fp_text'):
                if len(t) > 2 and t[1] == 'reference':
                    ref = ref or t[2]
            layer = (child(node, 'layer') or [None, 'F.Cu'])[1]
            pads = []
            for p in children(node, 'pad'):
                pat = child(p, 'at')
                if not pat:
                    continue
                dx, dy = rotate(float(pat[1]), float(pat[2]), rot)
                size = child(p, 'size')
                w, h = (float(size[1]), float(size[2])) if size else (0.5, 0.5)
                prot = (float(pat[3]) if len(pat) > 3 else rot) - rot
                if round(prot / 90) % 2:
                    w, h = h, w
                if round(rot / 90) % 2:
                    w, h = h, w
                net = child(p, 'net')
                pads.append(dict(x=fx + dx, y=fy + dy, w=w, h=h, net=net[2] if net and len(net) > 2 else ''))
            fps.append(dict(ref=ref or f'?{len(fps)}', x=fx, y=fy, rot=rot, layer=layer, pads=pads))
        elif kind in ('segment', 'arc'):
            s, e = xy(node, 'start'), xy(node, 'end')
            if not s or not e:
                continue
            w = child(node, 'width')
            net = child(node, 'net')
            seg = dict(a=s, b=e, w=float(w[1]) if w else 0.2, layer=child(node, 'layer')[1],
                       net=net[1] if net else '0')
            mid = xy(node, 'mid')
            if mid:
                seg['m'] = mid
            segs.append(seg)
        elif kind == 'via':
            at = xy(node, 'at')
            ls = child(node, 'layers')
            size = child(node, 'size')
            vias.append(dict(x=at[0], y=at[1], d=float(size[1]) if size else 0.6,
                             layers=list(ls[1:]) if ls else ['F.Cu', 'B.Cu']))
        elif kind == 'zone':
            ls = child(node, 'layers') or child(node, 'layer')
            pts = []
            poly = child(node, 'polygon')
            if poly and child(poly, 'pts'):
                pts = [(float(p[1]), float(p[2])) for p in children(child(poly, 'pts'), 'xy')]
            net = child(node, 'net_name')
            for ln in (ls[1:] if ls else []):
                if str(ln).endswith('.Cu'):
                    zones.append(dict(layer=ln, net=net[1] if net and len(net) > 1 else '', pts=pts))
        elif kind in ('gr_line', 'gr_rect', 'gr_arc', 'gr_circle', 'gr_poly'):
            ln = child(node, 'layer')
            if not ln or ln[1] != 'Edge.Cuts':
                continue
            if kind == 'gr_rect':
                (x0, y0), (x1, y1) = xy(node, 'start'), xy(node, 'end')
                edges += [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
            elif kind == 'gr_poly':
                pts = [(float(p[1]), float(p[2])) for p in children(child(node, 'pts'), 'xy')]
                edges += list(zip(pts, pts[1:] + pts[:1]))
            elif kind == 'gr_circle':
                (cx, cy), (ex, ey) = xy(node, 'center'), xy(node, 'end')
                r = math.hypot(ex - cx, ey - cy)
                pts = [(cx + r * math.cos(i * math.pi / 16), cy + r * math.sin(i * math.pi / 16)) for i in range(33)]
                edges += list(zip(pts, pts[1:]))
            elif kind == 'gr_arc' and xy(node, 'mid'):
                s, m, e = xy(node, 'start'), xy(node, 'mid'), xy(node, 'end')
                edges += [(s, m), (m, e)]
            else:
                s, e = xy(node, 'start'), xy(node, 'end')
                if s and e:
                    edges.append((s, e))
    used = {s['layer'] for s in segs} | {z['layer'] for z in zones}
    copper = sorted(set(copper) | {l for l in used if l.endswith('.Cu')}, key=layer_key)
    return dict(copper=copper, footprints=fps, segments=segs, vias=vias, zones=zones, edges=edges)


def bounds(board):
    pts = [p for e in board['edges'] for p in e]
    if not pts:
        pts = [(p['x'], p['y']) for f in board['footprints'] for p in f['pads']] + \
              [s['a'] for s in board['segments']] + [s['b'] for s in board['segments']]
    if not pts:
        return (0, 0, 10, 10)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def prefix(ref):
    m = re.match(r'[A-Za-z]+', ref)
    return m.group(0).upper() if m else ''


CONNECTOR = {'J', 'P', 'CN', 'USB', 'CON', 'X', 'SW'}
POWER = {'L', 'F', 'FB', 'BT', 'PS', 'VR', 'T'}
CHIP = {'U', 'IC', 'Y', 'Q', 'RN', 'M'}


def plane_layers(board):
    """几乎只有铜皮、走线很少的层当平面层（不画成走线）。"""
    count = {l: 0 for l in board['copper']}
    for s in board['segments']:
        count[s['layer']] = count.get(s['layer'], 0) + 1
    top = max(count.values() or [0])
    zl = {z['layer'] for z in board['zones']}
    return [l for l in board['copper'] if l in zl and count.get(l, 0) <= max(2, 0.05 * top)]


def chunks(seq, n):
    n = max(1, n)
    return [seq[i:i + n] for i in range(0, len(seq), n)]


def build_events(board, main=None, batch=40, fanout=3.0, chip_batch=6):
    fps = board['footprints']
    if not fps:
        raise SystemExit('板子里没有器件')
    mi = next((i for i, f in enumerate(fps) if f['ref'] == main), None) if main else None
    if main and mi is None:
        raise SystemExit(f'找不到器件 {main}')
    if mi is None:
        mi = max(range(len(fps)), key=lambda i: len(fps[i]['pads']))
    m = fps[mi]
    mx, my = m['x'], m['y']
    dist = lambda x, y: math.hypot(x - mx, y - my)
    ev = []

    pads = lambda ids: sum(max(1, len(fps[i]['pads'])) for i in ids)

    def add(kind, label, items, weight, layer=None, work=None):
        ev.append(dict(id=len(ev), kind=kind, label=label, layer=layer, weight=weight,
                       work=work if work is not None else max(1, len(items)), items=items))

    add('place', f'主芯片 {m["ref"]} 落地（{len(m["pads"])} 个焊盘）', [f'fp:{mi}'], 'heavy', work=len(m['pads']))
    rest = sorted((i for i in range(len(fps)) if i != mi), key=lambda i: dist(fps[i]['x'], fps[i]['y']))
    conn = [i for i in rest if prefix(fps[i]['ref']) in CONNECTOR]
    power = [i for i in rest if prefix(fps[i]['ref']) in POWER]
    chips = [i for i in rest if prefix(fps[i]['ref']) in CHIP and i not in conn + power]
    small = [i for i in rest if i not in conn + power + chips]
    refs = lambda ids: '、'.join(fps[i]['ref'] for i in ids[:3]) + ('等' if len(ids) > 3 else '')
    for g in chunks(conn, 4):
        add('place', f'接口 {refs(g)} 落位', [f'fp:{i}' for i in g], 'heavy', work=pads(g))
    for g in chunks(power, 4):
        add('place', f'电源器件 {refs(g)} 落位', [f'fp:{i}' for i in g], 'heavy', work=pads(g))
    for k, g in enumerate(chunks(chips, chip_batch), 1):
        add('place', f'其他芯片 第 {k} 批（{len(g)} 个）', [f'fp:{i}' for i in g], 'light', work=pads(g))
    for k, g in enumerate(chunks(small, batch), 1):
        add('place', f'小件 第 {k} 批（{len(g)} 个）', [f'fp:{i}' for i in g], 'light', work=pads(g))

    segs = board['segments']
    planes = plane_layers(board)
    near = lambda p: any(math.hypot(p[0] - q['x'], p[1] - q['y']) <= fanout for q in m['pads'])
    fan = [i for i, s in enumerate(segs) if s['layer'] not in planes and (near(s['a']) or near(s['b']))]
    if fan:
        add('fanout', f'{m["ref"]} 扇出：{len(fan)} 根线从焊盘一起往外长', [f'seg:{i}' for i in fan], 'heavy')
    taken = set(fan)
    signal = [l for l in board['copper'] if l not in planes]
    for li, layer in enumerate(signal, 1):
        ids = sorted((i for i, s in enumerate(segs) if s['layer'] == layer and i not in taken),
                     key=lambda i: min(dist(*segs[i]['a']), dist(*segs[i]['b'])))
        for k, g in enumerate(chunks(ids, batch)):
            tag = f'{layer} {li}/{len(signal)}'
            if k == 0:
                add('route', f'换层 {tag}：近的先出（{len(g)} 根）', [f'seg:{i}' for i in g], 'heavy', layer)
            else:
                add('route', f'{tag} 第 {k + 1} 批（{len(g)} 根）', [f'seg:{i}' for i in g], 'light', layer)
    vids = sorted(range(len(board['vias'])), key=lambda i: dist(board['vias'][i]['x'], board['vias'][i]['y']))
    for k, g in enumerate(chunks(vids, batch * 2), 1):
        add('via', f'过孔 第 {k} 批（{len(g)} 个）', [f'via:{i}' for i in g], 'light')
    for layer in planes:
        zs = [i for i, z in enumerate(board['zones']) if z['layer'] == layer]
        ss = [i for i, s in enumerate(segs) if s['layer'] == layer]
        nets = sorted({board['zones'][i]['net'] for i in zs if board['zones'][i]['net']})
        add('plane', f'整面铜 {layer}（{"、".join(nets) or "平面"}）一次压上', [f'zone:{i}' for i in zs] + [f'seg:{i}' for i in ss],
            'heavy', layer, work=max(1, len(zs)) * 10)
    pour = [i for i, z in enumerate(board['zones']) if z['layer'] not in planes]
    if pour:
        add('pour', f'信号层铺铜（{len(pour)} 块）', [f'zone:{i}' for i in pour], 'light')
    add('drc', '规则检查：报错一条条点掉，清零', [], 'heavy', work=1)
    return dict(main=m['ref'], copper=board['copper'], signal=signal, planes=planes, events=ev)


def info(board, main=None):
    e = build_events(board, main)
    x0, y0, x1, y1 = bounds(board)
    return dict(size_mm=[round(x1 - x0, 2), round(y1 - y0, 2)], copper=board['copper'], signal=e['signal'],
                planes=e['planes'], footprints=len(board['footprints']), segments=len(board['segments']),
                vias=len(board['vias']), zones=len(board['zones']), main=e['main'], events=len(e['events']))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('info'); a.add_argument('pcb'); a.add_argument('--main')
    b = sub.add_parser('events'); b.add_argument('pcb'); b.add_argument('out')
    b.add_argument('--main'); b.add_argument('--batch', type=int, default=40)
    b.add_argument('--fanout', type=float, default=3.0); b.add_argument('--chip-batch', type=int, default=6)
    args = ap.parse_args()
    board = load(args.pcb)
    if args.cmd == 'info':
        print(json.dumps(info(board, args.main), ensure_ascii=False, indent=1))
        return
    res = build_events(board, args.main, args.batch, args.fanout, args.chip_batch)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    heavy = sum(e['weight'] == 'heavy' for e in res['events'])
    print(f'{len(res["events"])} 个事件（重 {heavy}，轻 {len(res["events"]) - heavy}）；'
          f'主芯片 {res["main"]}；信号层 {len(res["signal"])}，平面层 {len(res["planes"])} → {args.out}')


if __name__ == '__main__':
    main()
