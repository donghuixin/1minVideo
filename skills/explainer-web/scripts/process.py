#!/usr/bin/env python3
"""把找来的素材处理成同一种画风，并转成网页能直接用的数据。

  python3 process.py engrave  in.jpg out.png [--box x0,y0,x1,y1] [--size 720x720] [--spacing 4.6] [--invert] [--cross]
        照片 → 版画排线稿（透明底、纸白线）。已经是黑白版画的图加 --invert --plain 只做反相。
  python3 process.py points   in.png out.json [--n 5000] [--by alpha|luma|dark]
        图 → 点云 [[x,y,亮度]...]，给 FX.points / FX.morph 用。亮处和轮廓处点更密。
  python3 process.py dots     mask.png out.json [--step 4]
        黑白蒙版 → 规则点阵（例如无国界的大陆点阵）。
  python3 process.py cutout   in.jpg out.png [--model isnet-anime] [--keep 0.02]
        去背景（需要 rembg），并删掉面积很小的零碎块。
  python3 process.py sheet    目录 out.jpg
        把目录里的图拼成一张，方便一次看完全部素材。
依赖：Pillow、numpy；points 的轮廓加权与 cutout 的清理需要 scipy。
"""
import argparse, glob, json, os

import numpy as np
from PIL import Image, ImageOps

PAPER = (239, 226, 206)


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, separators=(',', ':'))


def load_gray(path, box=None, size=None, invert=False, gamma=1.0):
    im = Image.open(path).convert('L')
    if box:
        im = im.crop(box)
    if size:
        im = ImageOps.fit(im, size, Image.LANCZOS)
    a = np.asarray(ImageOps.autocontrast(im, cutoff=1)).astype(float) / 255
    return (1 - a if invert else a) ** gamma


def hatch(lum, spacing=4.6, warp=2.2, angle=0.0):
    """亮度 → 线条粗细：越亮的地方线越粗，暗部留空。warp 让线有手刻的起伏。"""
    h, w = lum.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    v = (-np.sin(angle) * xx + np.cos(angle) * yy) + warp * np.sin(xx / 37.0) + warp * 0.6 * np.sin(yy / 53.0 + xx / 91.0)
    dist = np.abs(((v / spacing) % 1.0) - 0.5) * 2
    return np.clip((np.clip(lum, 0, 1) * 0.95 - dist) * spacing * 0.9 + 0.5, 0, 1) * np.clip(lum * 3, 0, 1)


def engrave(src, out, box=None, size=None, spacing=4.6, invert=False, plain=False, cross=False, gamma=1.1, color=PAPER):
    lum = load_gray(src, box, size, invert, gamma)
    ink = lum if plain else hatch(lum, spacing)
    if cross and not plain:
        ink = np.maximum(ink, hatch(lum ** 1.8, spacing * 1.4, angle=0.9) * 0.55)
    h, w = ink.shape
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = color
    rgba[..., 3] = (np.clip(ink, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(rgba).save(out, optimize=True)
    return w, h


def points(src, out, n=5000, by='alpha', seed=3):
    im = Image.open(src).convert('RGBA')
    a = np.asarray(im).astype(float) / 255
    lum = 0.3 * a[..., 0] + 0.59 * a[..., 1] + 0.11 * a[..., 2]
    mask = {'alpha': a[..., 3], 'luma': lum * a[..., 3], 'dark': (1 - lum) * a[..., 3]}[by]
    solid = mask > 0.5
    weight = mask * (0.35 + 0.65 * lum ** 2)
    try:                                              # 轮廓加权：边缘的点更密，形状更容易认
        from scipy import ndimage
        weight = weight + (solid & ~ndimage.binary_erosion(solid, iterations=2)) * 2.5
    except ImportError:
        pass
    ys, xs = np.nonzero(solid.any(axis=1))[0], np.nonzero(solid.any(axis=0))[0]
    if not len(ys):
        raise SystemExit('图里没有可采样的区域')
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    w = weight[y0:y1, x0:x1]
    rng = np.random.default_rng(seed)
    idx = rng.choice(w.size, n, p=(w / w.sum()).ravel())
    py, px = np.unravel_index(idx, w.shape)
    lv = lum[y0:y1, x0:x1].ravel()[idx]
    pts = [[round(float(x + rng.random()), 1), round(float(y + rng.random()), 1), round(float(l), 2)] for x, y, l in zip(px, py, lv)]
    write_json(out, {'w': int(x1 - x0), 'h': int(y1 - y0), 'ox': int(x0), 'oy': int(y0), 'pts': pts})
    return len(pts)


def dots(src, out, step=4):
    a = np.asarray(Image.open(src).convert('L'))
    pts = [[int(x), int(y)] for y in range(0, a.shape[0], step) for x in range(0, a.shape[1], step) if a[y, x] > 127]
    write_json(out, {'w': a.shape[1], 'h': a.shape[0], 'step': step, 'pts': pts})
    return len(pts)


def cutout(src, out, model='isnet-anime', keep=0.02):
    from rembg import new_session, remove
    from scipy import ndimage
    res = remove(Image.open(src).convert('RGB'), session=new_session(model), post_process_mask=True)
    a = np.array(res)
    solid = a[..., 3] > 24
    lab, n = ndimage.label(ndimage.binary_closing(solid, iterations=2))
    if n:
        sizes = ndimage.sum(solid, lab, range(1, n + 1))
        a[..., 3] = np.where(np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s > keep * sizes.max()]), a[..., 3], 0)
    res = Image.fromarray(a)
    res.crop(res.getchannel('A').point(lambda v: 255 if v > 24 else 0).getbbox()).save(out)


def sheet(folder, out, height=300):
    files = sorted(f for f in glob.glob(os.path.join(folder, '*')) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')))
    ims = [Image.open(f).convert('RGBA') for f in files]
    ims = [im.resize((max(1, int(im.width * height / im.height)), height)) for im in ims]
    canvas = Image.new('RGB', (sum(im.width for im in ims) or 1, height), (11, 10, 9))
    x = 0
    for im in ims:
        canvas.paste(im, (x, 0), im); x += im.width
    canvas.save(out, quality=88)
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('engrave'); e.add_argument('src'); e.add_argument('out'); e.add_argument('--box'); e.add_argument('--size')
    e.add_argument('--spacing', type=float, default=4.6); e.add_argument('--invert', action='store_true'); e.add_argument('--plain', action='store_true'); e.add_argument('--cross', action='store_true')
    p = sub.add_parser('points'); p.add_argument('src'); p.add_argument('out'); p.add_argument('--n', type=int, default=5000); p.add_argument('--by', default='alpha', choices=['alpha', 'luma', 'dark'])
    d = sub.add_parser('dots'); d.add_argument('src'); d.add_argument('out'); d.add_argument('--step', type=int, default=4)
    c = sub.add_parser('cutout'); c.add_argument('src'); c.add_argument('out'); c.add_argument('--model', default='isnet-anime'); c.add_argument('--keep', type=float, default=0.02)
    s = sub.add_parser('sheet'); s.add_argument('folder'); s.add_argument('out')
    a = ap.parse_args()
    if a.cmd == 'engrave':
        box = tuple(int(v) for v in a.box.split(',')) if a.box else None
        size = tuple(int(v) for v in a.size.lower().split('x')) if a.size else None
        print(engrave(a.src, a.out, box, size, a.spacing, a.invert, a.plain, a.cross))
    elif a.cmd == 'points':
        print(points(a.src, a.out, a.n, a.by), '个点')
    elif a.cmd == 'dots':
        print(dots(a.src, a.out, a.step), '个点')
    elif a.cmd == 'cutout':
        cutout(a.src, a.out, a.model, a.keep)
    else:
        print(len(sheet(a.folder, a.out)), '张')


if __name__ == '__main__':
    main()
