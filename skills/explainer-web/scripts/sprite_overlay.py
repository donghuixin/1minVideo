#!/usr/bin/env python3
"""把帧动画角色叠到一段已经录好的视频上（例如四宫格录屏空着的那一格），角色状态随事件切换。

  python3 sprite_overlay.py 配置.json 输入.mp4 输出.mp4
  python3 sprite_overlay.py 配置.json 输入.mp4 预览目录 --times 3,10,18     # 只出几张预览图

配置.json：
{
  "frames": "素材目录/{who}_{pose}_{i}.png",         每个动作 4 帧，512×512 透明 PNG，脚底在 (256, 481)
  "region": [980, 550, 910, 512],                      叠加区域 x, y, 宽, 高（1920×1080 坐标）
  "title": "实时状态",
  "who": [{"id": "claude", "name": "Claude", "color": "#ff9f6b"}, …],
  "phases": [{"label": "原理图阶段", "start": 0, "end": 24.7, "finish": {"gpt": 6.72, "claude": 15.66, "gemini": 21.31}},
             {"label": "PCB 阶段", "start": 26.712, "end": 65.9, "finish": {…}}],
  "labels": {"writing": "绘制中", "relaxed": "完成 · 摸鱼", "smug": "完成 · 得意"}
}
每个阶段里：还没完成的角色奋笔疾书（writing）；完成的悠闲（relaxed）；第一名在第二名也完成后改成得意（smug）。
阶段之外不画；每个阶段开头、结尾淡入淡出 0.25 秒；状态切换时角色弹一下。
解码、叠加、编码在一条管道里完成，音频原样复制。
"""
import argparse, json, math, os, subprocess, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')
POSES = {'writing': (0.6667, 0.35, 'bob'), 'thinking': (2.4, 2.4, 'breath'), 'relaxed': (1.7143, 1.714, 'sway'), 'smug': (1.3333, 1.333, 'sway')}


def font(size, bold=False):
    for name in (['NotoSansCJK-Bold.ttc'] if bold else []) + ['NotoSansCJK-Medium.ttc', 'NotoSansCJK-Regular.ttc', 'NotoSansSC-Regular.otf']:
        for root in ('/usr/share/fonts', '/System/Library/Fonts', os.path.expanduser('~/Library/Fonts')):
            for dp, _, fs in os.walk(root):
                if name in fs:
                    return ImageFont.truetype(os.path.join(dp, name), size)
    return ImageFont.load_default()


def hexrgb(h):
    h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def state(cfg, who, t):
    """返回 (动作, 切换时刻, 阶段) 或 None（不在任何阶段里）。"""
    for ph in cfg['phases']:
        if ph['start'] <= t < ph['end'] + 0.3:
            fin = ph['finish']; order = sorted(fin, key=fin.get)
            if t < fin[who]:
                return 'writing', ph['start'], ph
            done_after = [o for o in order if fin[o] > fin[who] and fin[o] <= t]
            if who == order[0] and done_after:
                return 'smug', fin[done_after[0]], ph
            return 'relaxed', fin[who], ph
    return None


def visibility(cfg, t):
    for ph in cfg['phases']:
        if ph['start'] <= t <= ph['end']:
            return max(0.0, min(1.0, (t - ph['start']) / 0.25 if ph['start'] > 0 else 1.0, (ph['end'] - t) / 0.25))
    return 0.0


class Overlay:
    def __init__(self, cfg):
        self.cfg = cfg; x, y, w, h = cfg['region']; self.W, self.H = w, h
        self.im = {}
        for o in cfg['who']:
            for pose in POSES:
                for i in range(4):
                    p = cfg['frames'].format(who=o['id'], pose=pose, i=i)
                    if os.path.exists(p):
                        a = cv2.imread(p, cv2.IMREAD_UNCHANGED).astype(np.float32) / 255.0
                        a[..., :3] *= a[..., 3:4]; self.im[o['id'], pose, i] = a
        n = len(cfg['who']); self.cx = [w * (2 * i + 1) / (2 * n) for i in range(n)]; self.base = h * 0.78; self.hgt = h * 0.58
        self.cards = {ph['label']: self.layer(lambda d, ph=ph: self.card(d, ph['label'])) for ph in cfg['phases']}
        self.pills = {}
        for pose, txt in cfg.get('labels', {'writing': '进行中', 'relaxed': '完成', 'smug': '完成 · 得意'}).items():
            col = {'writing': (255, 159, 10), 'relaxed': (48, 209, 88), 'smug': (10, 132, 255)}.get(pose, (200, 200, 200))
            L = self.layer(lambda d, txt=txt, col=col: self.pill(d, txt, col))
            ys, xs = np.where(L[..., 3] > 0); self.pills[pose] = L[ys.min():ys.max() + 1, xs.min():xs.max() + 1]

    def layer(self, fn):
        im = Image.new('RGBA', (self.W, self.H), (0, 0, 0, 0)); fn(ImageDraw.Draw(im))
        a = np.asarray(im).astype(np.float32)[..., [2, 1, 0, 3]] / 255.0; a[..., :3] *= a[..., 3:4]; return a

    def card(self, d, phase):
        d.rounded_rectangle((0, 0, self.W - 1, self.H - 1), 26, fill=(28, 28, 30, 240), outline=(255, 255, 255, 22), width=1)
        d.text((30, 24), self.cfg.get('title', ''), font=font(26, True), fill=(245, 245, 247, 255))
        d.text((self.W - 30, 28), phase, font=font(22), fill=(134, 134, 139, 255), anchor='ra')
        for i, o in enumerate(self.cfg['who']):
            d.text((self.cx[i], self.base + 22), o['name'], font=font(26, True), fill=hexrgb(o.get('color', '#ffffff')) + (255,), anchor='ma')

    def pill(self, d, txt, col):
        f = font(22); w = d.textlength(txt, font=f) + 36
        d.rounded_rectangle((self.W / 2 - w / 2, 0, self.W / 2 + w / 2, 38), 19, fill=col + (46,), outline=col + (150,), width=2)
        d.text((self.W / 2, 19), txt, font=f, fill=col + (255,), anchor='mm')

    @staticmethod
    def over(dst, src, x, y, a=1.0):
        h, w = src.shape[:2]; x, y = int(round(x)), int(round(y))
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, dst.shape[1]), min(y + h, dst.shape[0])
        if x1 <= x0 or y1 <= y0:
            return
        s = src[y0 - y:y1 - y, x0 - x:x1 - x] * a; d = dst[y0:y1, x0:x1]
        d[..., :] = s + d * (1 - s[..., 3:4])

    def sprite(self, L, who, pose, t, cx, base, h, pop, idx):
        cyc, act, kind = POSES[pose]; tt = t + idx * 0.23
        src = self.im.get((who, pose, int((tt % cyc) / cyc * 4) % 4))
        if src is None:
            return
        v = (1 - math.cos(2 * math.pi * ((tt % act) / act))) / 2; s = h / 512 * pop
        dy, sx, sy, rot = (1.5 * v, 1 + 0.012 * v, 1 - 0.012 * v, 0) if kind == 'bob' else (0, 1 + 0.01 * v, 1 - 0.01 * v, 0) if kind == 'breath' else (0, 1, 1, math.radians(-1.2 + 2.4 * v))
        A = np.array([[math.cos(rot) * sx * s, -math.sin(rot) * sy * s], [math.sin(rot) * sx * s, math.cos(rot) * sy * s]])
        off = np.array([cx, base + dy * s]) - A @ np.array([256, 481.28])
        bx, by = int(cx - h * 0.7), int(base - h * 1.05)
        M = np.hstack([A, (off - [bx, by])[:, None]]).astype(np.float32)
        w = cv2.warpAffine(src, M, (int(h * 1.4), int(h * 1.15)), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        self.over(L, w, bx, by)

    def apply(self, frame, t):
        a = visibility(self.cfg, t)
        if a <= 0:
            return frame
        x, y, w, h = self.cfg['region']; ph = None; L = None
        for i, o in enumerate(self.cfg['who']):
            st = state(self.cfg, o['id'], t)
            if st is None:
                continue
            pose, since, ph = st
            if L is None:
                L = self.cards[ph['label']].copy()
            k = min(1.0, max(0.0, (t - since) / 0.4)) if since > ph['start'] else 1.0
            c = 1.70158; q = k - 1; pop = 0.86 + 0.14 * (1 + (c + 1) * q ** 3 + c * q ** 2)
            self.sprite(L, o['id'], pose, t, self.cx[i], self.base, self.hgt, pop, i)
            pl = self.pills[pose]; self.over(L, pl, self.cx[i] - pl.shape[1] / 2, self.base + 64, min(1.0, 2 * k))
        if L is None:
            return frame
        L *= a; reg = frame[y:y + h, x:x + w].astype(np.float32) / 255.0
        frame[y:y + h, x:x + w] = np.clip((L[..., :3] + reg * (1 - L[..., 3:4])) * 255 + 0.5, 0, 255).astype(np.uint8)
        return frame


def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate', '-of', 'csv=p=0', path],
                         capture_output=True, text=True, check=True).stdout.strip().split(',')
    n, d = out[2].split('/'); return int(out[0]), int(out[1]), float(n) / float(d)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('--times')
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding='utf-8')); ov = Overlay(cfg); W, H, fps = probe(a.src)
    if a.times:
        os.makedirs(a.out, exist_ok=True)
        for t in (float(x) for x in a.times.split(',')):
            raw = subprocess.run([FFMPEG, '-v', 'error', '-ss', str(t), '-i', a.src, '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], capture_output=True).stdout
            cv2.imwrite(os.path.join(a.out, f'overlay_{t:g}.jpg'), ov.apply(np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy(), t))
        return
    dec = subprocess.Popen([FFMPEG, '-v', 'error', '-i', a.src, '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
    tmp = a.out + '.tmp.mp4'
    enc = subprocess.Popen([FFMPEG, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', f'{fps:g}', '-i', '-', '-i', a.src,
                            '-map', '0:v', '-map', '1:a?', '-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-c:a', 'copy',
                            '-movflags', '+faststart', tmp], stdin=subprocess.PIPE)
    n = 0
    while True:
        b = dec.stdout.read(W * H * 3)
        if len(b) < W * H * 3:
            break
        enc.stdin.write(ov.apply(np.frombuffer(b, np.uint8).reshape(H, W, 3).copy(), n / fps).tobytes()); n += 1
    enc.stdin.close(); enc.wait(); dec.wait()
    if enc.returncode:
        sys.exit('编码失败')
    os.replace(tmp, a.out); print(a.out, n, 'frames')


if __name__ == '__main__':
    main()
