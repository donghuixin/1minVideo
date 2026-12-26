#!/usr/bin/env python3
"""把 KiCad 板子数据与逐拍时间表装进 fx.js 发光 Canvas 舞台，并同步生成重拍增强音效表 cues.json。

  python3 stage.py build 板子.kicad_pcb timeline.json 舞台目录 [--audio beat.wav] [--cues cues.json]
          [--size 1920,1080] [--title "4 层板 · 逐拍辉光生成"] [--hook "一句话任务"] [--label 用量] [--ending "额度 5 小时后重置"]

生成的舞台目录：
  - 双击 index.html（或 python3 -m http.server）即可拖动进度条预览点云落芯片、发光粒子河、2.5D 层叠展开、玻璃碎裂与故障反转；
  - 直接兼容 explainer-web/scripts/record.py（sheet / gif / video --fps 60）逐帧无损录制；
  - --cues 输出的 cues.json 可直接交给 explainer-web/scripts/sound.py mix 合成 boom/whoosh/shatter/bell 重击音效轨。
"""
import argparse, json, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_events  # noqa: E402

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'template')


def compact_board(board):
    x0, y0, x1, y1 = pcb_events.bounds(board)
    pad = max(x1 - x0, y1 - y0) * 0.06 + 1.0
    rnd = lambda v: round(float(v), 3)
    fps = [dict(ref=f['ref'], x=rnd(f['x']), y=rnd(f['y']), layer=f['layer'],
                pads=[dict(x=rnd(p['x']), y=rnd(p['y']), w=rnd(p['w']), h=rnd(p['h'])) for p in f['pads']])
           for f in board['footprints']]
    segs = [dict(a=[rnd(s['a'][0]), rnd(s['a'][1])], b=[rnd(s['b'][0]), rnd(s['b'][1])],
                 w=rnd(s['w']), layer=s['layer']) for s in board['segments']]
    vias = [dict(x=rnd(v['x']), y=rnd(v['y']), d=rnd(v['d'])) for v in board['vias']]
    zones = [dict(layer=z['layer'], net=z['net'], pts=[[rnd(p[0]), rnd(p[1])] for p in z['pts']]) for z in board['zones']]
    edges = [[[rnd(a[0]), rnd(a[1])], [rnd(b[0]), rnd(b[1])]] for a, b in board['edges']]
    return dict(copper=board['copper'], bbox=[rnd(x0 - pad), rnd(y0 - pad), rnd(x1 + pad), rnd(y1 + pad)],
                footprints=fps, segments=segs, vias=vias, zones=zones, edges=edges)


def build_cues(tl):
    """按关键重拍生成 sound.py 音效提示表：推进风声、主芯片与 2.5D 重击、换层清脆铃、DRC 碎裂。"""
    cues = [dict(at=round(max(0.05, tl['start']), 3), sound='whoosh', gain=-11, lead=0.45, args=dict(d=0.85))]
    last_of_layer = {}
    for idx, e in enumerate(tl['events']):
        if e.get('layer'):
            last_of_layer[e['layer']] = idx
    plane_marked = False
    for idx, e in enumerate(tl['events']):
        t = round(float(e['t']), 3)
        if idx == 0 or e['kind'] == 'fanout':
            cues.append(dict(at=t, sound='boom', gain=-8, args=dict(d=1.8)))
        elif e['kind'] == 'plane' and not plane_marked:
            cues.append(dict(at=t, sound='boom', gain=-9, args=dict(d=2.2)))
            cues.append(dict(at=t, sound='whoosh', gain=-11, lead=0.35, args=dict(d=0.9)))
            plane_marked = True
        elif e['kind'] == 'drc':
            cues.append(dict(at=t, sound='shatter', gain=-9, reverb=0.25))
        if e.get('layer') and last_of_layer.get(e['layer']) == idx:
            cues.append(dict(at=round(t + tl['beat_dur'] * 0.55, 3), sound='bell', gain=-14, args=dict(f=784.0, d=1.6)))
        if e.get('color_change'):
            cues.append(dict(at=t, sound='bell', gain=-12, args=dict(f=1046.5, d=1.2)))
    return dict(duration=round(float(tl['end']) + 0.5, 2), cues=cues)


def build_stage(pcb_path, tl_path, out_dir, audio=None, cues_out=None, size=(1920, 1080),
                title='', hook='', label='用量', ending='额度 5 小时后重置', anticipate=0.08):
    board = pcb_events.load(pcb_path)
    with open(tl_path, encoding='utf-8') as f:
        tl = json.load(f)
    os.makedirs(out_dir, exist_ok=True)
    for name in ('index.html', 'fx.js', 'stage.js'):
        shutil.copy2(os.path.join(TEMPLATE_DIR, name), os.path.join(out_dir, name))
    audio_rel = None
    if audio:
        audio_rel = os.path.basename(audio)
        dst_audio = os.path.join(out_dir, audio_rel)
        if os.path.abspath(audio) != os.path.abspath(dst_audio):
            shutil.copy2(audio, dst_audio)
    opts = dict(width=size[0], height=size[1], title=title, hook=hook, label=label, ending=ending,
                anticipate=anticipate, audio=audio_rel, boardName=os.path.basename(pcb_path))
    payload = dict(board=compact_board(board), tl=tl, opts=opts)
    with open(os.path.join(out_dir, 'data.js'), 'w', encoding='utf-8') as f:
        f.write('window.PCB_STAGE = ')
        json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))
        f.write(';\n')
    cues = build_cues(tl)
    if cues_out:
        os.makedirs(os.path.dirname(os.path.abspath(cues_out)), exist_ok=True)
        with open(cues_out, 'w', encoding='utf-8') as f:
            json.dump(cues, f, ensure_ascii=False, indent=1)
    return cues


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('pcb'); b.add_argument('timeline'); b.add_argument('out')
    b.add_argument('--audio'); b.add_argument('--cues')
    b.add_argument('--size', default='1920,1080')
    b.add_argument('--title', default=''); b.add_argument('--hook', default='')
    b.add_argument('--label', default='用量'); b.add_argument('--ending', default='额度 5 小时后重置')
    b.add_argument('--anticipate', type=float, default=0.08)
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split(','))
    cues = build_stage(a.pcb, a.timeline, a.out, a.audio, a.cues, (w, h), a.title, a.hook, a.label, a.ending, a.anticipate)
    print(f'发光舞台 → {a.out}/index.html（音效提示 {len(cues["cues"])} 条' + (f' → {a.cues}' if a.cues else '') + '）')


if __name__ == '__main__':
    main()
