#!/usr/bin/env python3
"""生成一块四层示例板（KiCad 7 格式）和一段 120 BPM 鼓点，用来试跑整条流程。全部由程序生成。

  python3 demo.py 输出目录 [--seconds 40] [--bpm 120]

输出：demo.kicad_pcb、beat.wav。
"""
import argparse, math, os, random, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from beats import write_wav  # noqa: E402


def board_text(seed=7):
    rnd = random.Random(seed)
    W, H = 80.0, 50.0
    out = ['(kicad_pcb (version 20221018) (generator demo)',
           '  (layers (0 "F.Cu" signal) (1 "In1.Cu" power) (2 "In2.Cu" signal) (31 "B.Cu" signal)'
           ' (44 "Edge.Cuts" user))',
           '  (net 0 "") (net 1 "GND") (net 2 "+3V3")']
    nets = [3]

    def net():
        n = nets[0]; nets[0] += 1
        out.append(f'  (net {n} "N{n}")')
        return n

    fps = []

    def fp(ref, x, y, pads, layer='F.Cu', rot=0):
        body = [f'  (footprint "demo:{ref}" (layer "{layer}") (at {x:.3f} {y:.3f} {rot})',
                f'    (property "Reference" "{ref}")']
        for i, (px, py, w, h, n) in enumerate(pads, 1):
            body.append(f'    (pad "{i}" smd rect (at {px:.3f} {py:.3f}) (size {w} {h}) (layers "{layer}") (net {n} "N{n}"))')
        body.append('  )')
        out.extend(body)
        fps.append((ref, x, y, pads))

    cx, cy = 40.0, 25.0
    bga = [((i - 3.5) * 1.0, (j - 3.5) * 1.0, 0.45, 0.45, 0) for i in range(8) for j in range(8)]
    fp('U1', cx, cy, bga)
    fp('J1', 6, 25, [(0, (i - 4.5) * 2.0, 1.6, 1.0, 0) for i in range(10)])
    fp('J2', 74, 12, [((i - 2) * 1.5, 0, 0.8, 1.8, 0) for i in range(5)])
    fp('L1', 66, 40, [(-2, 0, 2.0, 3.0, 2), (2, 0, 2.0, 3.0, 2)])
    fp('F1', 14, 42, [(-1.2, 0, 1.0, 1.4, 2), (1.2, 0, 1.0, 1.4, 2)])
    fp('U2', 58, 22, [((i % 4 - 1.5) * 1.27, (-2.2 if i < 4 else 2.2), 0.5, 1.2, 0) for i in range(8)])
    fp('U3', 22, 14, [((i % 4 - 1.5) * 1.27, (-2.2 if i < 4 else 2.2), 0.5, 1.2, 0) for i in range(8)])
    small = []
    for k in range(36):
        while True:
            x, y = rnd.uniform(14, 70), rnd.uniform(6, 44)
            if abs(x - cx) > 7 or abs(y - cy) > 7:
                break
        ref = ('R' if k % 2 else 'C') + str(k + 1)
        rot = rnd.choice([0, 90])
        fp(ref, x, y, [(-0.8, 0, 0.7, 0.9, 0), (0.8, 0, 0.7, 0.9, 0)], rot=rot)
        small.append((x, y))

    def seg(a, b, layer, n, w=0.2):
        out.append(f'  (segment (start {a[0]:.3f} {a[1]:.3f}) (end {b[0]:.3f} {b[1]:.3f}) (width {w}) (layer "{layer}") (net {n}))')

    # 扇出：U1 外两圈焊盘向外短线 + 过孔
    for (px, py, _, _, _) in bga:
        if max(abs(px), abs(py)) < 2.5:
            continue
        n = net()
        a = (cx + px, cy + py)
        d = 1.6
        b = (cx + px + math.copysign(d, px) * (abs(px) >= abs(py)), cy + py + math.copysign(d, py) * (abs(py) > abs(px)))
        seg(a, b, 'F.Cu', n, 0.15)
        out.append(f'  (via (at {b[0]:.3f} {b[1]:.3f}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {n}))')
        # 再按层走到一个小件
        tx, ty = rnd.choice(small)
        layer = rnd.choice(['F.Cu', 'In2.Cu', 'B.Cu', 'In2.Cu', 'B.Cu'])
        mid = (tx, b[1]) if rnd.random() < 0.5 else (b[0], ty)
        seg(b, mid, layer, n); seg(mid, (tx - 0.8, ty), layer, n)
    # 接口和电源
    for i in range(10):
        n = net()
        a = (6.8, 25 + (i - 4.5) * 2.0)
        b = (cx - 4.5, cy + (i - 4.5) * 0.8)
        seg(a, (20, a[1]), 'In2.Cu', n, 0.25); seg((20, a[1]), (28, b[1]), 'In2.Cu', n, 0.25); seg((28, b[1]), b, 'In2.Cu', n, 0.25)
    seg((64, 40), (40, 40), 'B.Cu', 2, 0.8); seg((40, 40), (40, 30), 'B.Cu', 2, 0.8)
    seg((15.2, 42), (40, 42), 'F.Cu', 2, 0.6)
    out.append(f'  (zone (net 1) (net_name "GND") (layer "In1.Cu") (polygon (pts (xy 1 1) (xy {W - 1} 1) (xy {W - 1} {H - 1}) (xy 1 {H - 1}))))')
    out.append(f'  (gr_rect (start 0 0) (end {W} {H}) (layer "Edge.Cuts") (width 0.1))')
    out.append(')')
    return '\n'.join(out) + '\n'


def drum(seconds=40.0, bpm=120.0, sr=22050):
    n = int(seconds * sr)
    x = np.zeros(n, np.float32)
    beat = 60.0 / bpm
    t = np.arange(int(0.25 * sr)) / sr
    kick = np.sin(2 * np.pi * (50 * t + 70 * (1 - np.exp(-t * 30)) / 30)) * np.exp(-t * 14)
    hat = np.random.RandomState(3).randn(int(0.05 * sr)) * np.exp(-np.arange(int(0.05 * sr)) / sr * 90) * 0.15
    k = 0
    while k * beat < seconds:
        i = int((0.5 + k * beat) * sr)
        amp = 1.0 if k % 4 == 0 else 0.7
        seg = kick[: max(0, min(len(kick), n - i))] * amp
        x[i:i + len(seg)] += seg
        j = int((0.5 + (k + 0.5) * beat) * sr)
        h = hat[: max(0, min(len(hat), n - j))]
        x[j:j + len(h)] += h
        k += 1
    return x * 0.8, sr


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out'); ap.add_argument('--seconds', type=float, default=40.0); ap.add_argument('--bpm', type=float, default=120.0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'demo.kicad_pcb'), 'w', encoding='utf-8') as f:
        f.write(board_text())
    x, sr = drum(a.seconds, a.bpm)
    write_wav(os.path.join(a.out, 'beat.wav'), x, sr)
    print(f'示例板 → {a.out}/demo.kicad_pcb；{a.bpm:g} BPM 鼓点 {a.seconds:g} 秒 → {a.out}/beat.wav（首拍在 0.5 秒）')


if __name__ == '__main__':
    main()
