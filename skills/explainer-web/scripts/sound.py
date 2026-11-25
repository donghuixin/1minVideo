#!/usr/bin/env python3
"""按提示表合成音效和配乐，并和人声混成一条音轨。所有声音都由程序生成，没有版权问题。

  python3 sound.py mix cues.json 输出目录 [--voice voice.wav] [--anchors anchors.json]
  python3 sound.py list                     # 列出可用的音色和参数
  python3 sound.py demo out.wav             # 把每种音色各放一遍，先听再选

cues.json：
  {"duration": 79.3,
   "cues": [
     {"at": 10.3, "sound": "shatter", "gain": -9, "reverb": 0.35},
     {"at": 9.0,  "sound": "whoosh", "gain": -11, "lead": 0.6, "args": {"d": 1.1}},
     {"at": 0.2,  "sound": "pad", "bus": "music", "gain": -15, "args": {"freqs": [73.4, 110, 146.8], "d": 14, "cutoff": 700}}
   ]}
"at" 用设计时间书写；给了 --anchors 就自动换算成配音时间（加 "clock": "voice" 的提示不换算）。
"lead" 让声音提前这么多秒开始（转场风声要抢在切镜之前）。"bus" 为 music 的在人声出现时压低约 6 dB。
输出 mix.wav（成片用）、stem_voice.wav、stem_music_sfx.wav（分轨，方便在剪辑软件里再调）。
依赖：numpy、scipy、soundfile。
"""
import argparse, json, os

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48000
_rng = np.random.default_rng(7)


def T(d): return np.arange(int(d * SR)) / SR
def noise(d): return _rng.standard_normal(int(d * SR))
def db(g): return 10 ** (g / 20)
def norm(x): m = np.max(np.abs(x)); return x / m if m else x
def lp(x, f, o=2): return sosfilt(butter(o, f, 'low', fs=SR, output='sos'), x, axis=0)
def hp(x, f, o=2): return sosfilt(butter(o, f, 'high', fs=SR, output='sos'), x, axis=0)
def bp(x, lo, hi, o=2): return sosfilt(butter(o, [lo, hi], 'band', fs=SR, output='sos'), x, axis=0)
def saw(f, t, ph=0.0): return 2 * ((f * t + ph) % 1) - 1


def env(n, a, r, curve=2.0):
    e = np.ones(n); na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    if na: e[:na] = np.linspace(0, 1, na) ** curve
    if nr: e[-nr:] *= np.linspace(1, 0, nr) ** curve
    return e


def pan(x, p=0.0):
    p = np.asarray(p)
    return np.stack([x * np.cos((p + 1) * np.pi / 4), x * np.sin((p + 1) * np.pi / 4)], 1)


# ---------- 音色 ----------
def whoosh(d=0.9, lo=300, hi=5000, up=True, peak=0.6):
    """翻页、转场的风声：一组由低到高（或反向）依次亮起的噪声频带。"""
    n = int(d * SR); x = noise(d); t = np.arange(n) / n; out = np.zeros(n); bands = 7
    for i in range(bands):
        fc = lo * (hi / lo) ** (i / (bands - 1)); centre = (i / (bands - 1)) if up else 1 - i / (bands - 1)
        out += bp(x, fc * 0.7, min(SR / 2 - 100, fc * 1.4)) * np.exp(-((t - centre * 0.8 - 0.1) / 0.22) ** 2)
    e = np.interp(t, [0, peak, 1], [0, 1, 0]) ** 1.6
    return pan(norm(out * e), np.linspace(-0.6, 0.6, n) * (1 if up else -1))


def shatter(d=1.4, pieces=90):
    """玻璃碎裂：一下高频爆裂 + 一把随机的清脆叮声 + 低频闷响。"""
    n = int(d * SR); out = np.zeros((n, 2))
    burst = hp(noise(0.5), 2500) * np.exp(-T(0.5) / 0.08); out[:len(burst)] += pan(burst * 0.7)
    for _ in range(pieces):
        t0 = abs(_rng.normal(0, 0.18)); f = _rng.uniform(2200, 9500); dk = _rng.uniform(0.02, 0.18); g = T(dk * 5)
        s = np.sin(2 * np.pi * f * g) * np.exp(-g / dk) * _rng.uniform(0.2, 1)
        i = int(t0 * SR); j = min(n, i + len(s)); out[i:j] += pan(s[:j - i], _rng.uniform(-0.8, 0.8))
    thud = np.sin(2 * np.pi * 70 * T(0.3)) * np.exp(-T(0.3) / 0.06); out[:len(thud)] += pan(thud * 0.8)
    return norm(out)


def boom(d=3.0, f0=60, f1=26):
    """低音重击：用在重要画面出现的那一帧。"""
    t = T(d); f = f1 + (f0 - f1) * np.exp(-t / 0.35)
    return norm(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.9) + lp(noise(d), 140) * np.exp(-t / 0.25) * 2.5)


def bell(f=587.3, d=5.0):
    """钟声 / 轻铃：f 高于 1000 时听起来是提示音。"""
    t = T(d); parts = [(1, 1, 3.5), (2.0, 0.5, 2.4), (2.76, 0.4, 1.6), (4.07, 0.25, 1.0), (5.4, 0.18, 0.6), (0.5, 0.3, 4.0)]
    return norm(sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / (dk * d / 5)) for r, a, dk in parts if f * r < SR / 2) * (1 - np.exp(-t / 0.002)))


def tick():
    """钟摆的一下。"""
    x = noise(0.04) * np.exp(-T(0.04) / 0.004)
    return norm(bp(x, 1800, 5200) + 0.5 * np.sin(2 * np.pi * 2600 * T(0.04)) * np.exp(-T(0.04) / 0.01))


def glitch(d=0.6):
    """数字故障：随机音高的方波碎片和噪声。"""
    n = int(d * SR); out = np.zeros(n); i = 0
    while i < n:
        g = min(n - i, int(_rng.uniform(0.015, 0.06) * SR)); f = _rng.choice([90, 180, 330, 660, 1250, 2400])
        piece = np.round(np.sign(np.sin(2 * np.pi * f * np.arange(g) / SR)) * _rng.uniform(0.2, 1) * 4) / 4
        if _rng.random() < 0.3: piece = _rng.standard_normal(g) * 0.6
        out[i:i + g] = piece * (_rng.random() > 0.15); i += g
    return norm(hp(out, 120) * env(n, 0.005, 0.08, 1))


def shimmer(d=1.5, lo=2500, hi=7000, density=60, rise=True):
    """细碎的闪光声：粒子、光点出现时用。"""
    n = int(d * SR); out = np.zeros((n, 2))
    for _ in range(int(density * d)):
        t0 = _rng.uniform(0, d * 0.95); f = (lo + (hi - lo) * (t0 / d if rise else _rng.random())) * _rng.uniform(0.9, 1.1); g = _rng.uniform(0.04, 0.2)
        s = np.sin(2 * np.pi * f * T(g)) * np.hanning(int(g * SR)) * _rng.uniform(0.3, 1)
        i = int(t0 * SR); j = min(n, i + len(s)); out[i:j] += pan(s[:j - i], _rng.uniform(-0.9, 0.9))
    return norm(out)


def riser(d=1.5):
    """渐强上行：放在重击之前制造期待。"""
    t = T(d); f = 180 * (12 ** (t / d))
    return norm((np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.5 + hp(noise(d), 1500) * (t / d) * 0.8) * (t / d) ** 2)


def pad(freqs=(73.4, 110.0, 146.8), d=8.0, a=1.5, r=2.0, cutoff=1200, detune=0.004, voices=5):
    """合成器铺底：freqs 给和弦各音的频率。cutoff 低则暗、暖；高则亮、冷。"""
    t = T(d); s = np.zeros(len(t))
    for f in freqs:
        for v in range(voices):
            s += saw(f * (1 + detune * (v - (voices - 1) / 2)), t, _rng.random())
    return norm(lp(s, cutoff) * env(len(t), a, r, 1.5))


def choir(freqs=(146.8, 185.0, 220.0, 293.7), d=6.0, a=2.0, r=2.5):
    """合唱般的长音：锯齿波过“啊”元音的共振峰。宏大、神圣的场面用。"""
    t = T(d); s = np.zeros(len(t))
    for f in freqs:
        for v in range(6):
            s += saw(f * (1 + 0.006 * (v - 2.5)), t * (1 + 0.004 * np.sin(2 * np.pi * (4.8 + 0.3 * v) * t + v)), _rng.random())
    return norm((bp(s, 500, 1100) + bp(s, 1000, 1500) * 0.6 + lp(s, 400) * 0.4) * env(len(t), a, r, 1.4))


def braam(d=4.0, f=36.71):
    """低沉铜管：巨物登场。"""
    t = T(d); s = np.zeros(len(t))
    for m, amp in [(1, 1), (2, 0.8), (3, 0.5), (4, 0.35)]:
        for v in range(3):
            s += amp * saw(f * m * (1 + 0.003 * (v - 1)), t, _rng.random())
    s = np.tanh(s * 0.6); n = len(t); bright = lp(s, 1800); dark = lp(s, 220)
    k = np.clip(np.minimum(t / 0.15, np.exp(-np.maximum(0, t - 0.15) / 0.8)), 0, 1)
    return norm((dark * (1 - k) + bright * k) * env(n, 0.04, min(1.8, d / 2), 1.2))


def rumble(d=4.0):
    """持续的低频轰鸣：高速、紧张的段落垫在底下。"""
    t = T(d); return norm((lp(noise(d), 180, 4) * (0.7 + 0.3 * np.sin(2 * np.pi * 7 * t)) + 0.4 * np.sin(2 * np.pi * 48 * t)) * env(len(t), 0.3, 0.6, 1))


def heartbeat():
    """一次心跳（两下）。"""
    t = T(0.5); th = lambda dl: np.sin(2 * np.pi * 55 * (t - dl)) * np.exp(-np.clip(t - dl, 0, None) / 0.07) * (t >= dl)
    return norm(th(0) + 0.7 * th(0.22))


SOUNDS = {f.__name__: f for f in (whoosh, shatter, boom, bell, tick, glitch, shimmer, riser, pad, choir, braam, rumble, heartbeat)}


# ---------- 混音 ----------
def to_voice_time(anchors, o):
    for (n0, o0), (n1, o1) in zip(anchors, anchors[1:]):
        if o <= o1:
            return n0 + (n1 - n0) * (o - o0) / max(1e-6, o1 - o0)
    return anchors[-1][0]


def render(sheet, voice=None, anchors=None):
    """返回 (mix, stem_voice, stem_bed)，都是 float 数组。"""
    dur = sheet['duration']; N = int(dur * SR)
    bus = {'music': np.zeros((N + SR, 2)), 'sfx': np.zeros((N + SR, 2))}; send = np.zeros((N + SR, 2))
    for c in sheet['cues']:
        at = c['at'] if (anchors is None or c.get('clock') == 'voice') else to_voice_time(anchors, c['at'])
        x = SOUNDS[c['sound']](**c.get('args', {})); x = x if x.ndim == 2 else pan(x, c.get('pan', 0.0))
        i = max(0, int((at - c.get('lead', 0)) * SR)); j = min(len(send), i + len(x))
        if j <= i:
            continue
        x = x[:j - i] * db(c.get('gain', -12))
        bus[c.get('bus', 'sfx')][i:j] += x
        send[i:j] += x * c.get('reverb', 0.25)
    # 混响：衰减的滤波噪声当作脉冲响应
    n = int(2.8 * SR); it = np.arange(n) / SR
    ir = np.stack([lp(_rng.standard_normal(n), 6000) * np.exp(-it / tau) for tau in (0.7, 0.72)], 1); ir /= np.sqrt(np.sum(ir ** 2))
    wet = np.stack([fftconvolve(send[:, ch], ir[:, ch])[:len(send)] for ch in range(2)], 1)
    vo = np.zeros(N + SR)
    if voice is not None:
        vo[:min(len(voice), len(vo))] = voice[:len(vo)]
        vo = vo / (np.max(np.abs(vo)) or 1) * db(-3)
    level = lp(np.abs(vo), 6); level = np.clip(level / (level.max() or 1) * 4, 0, 1)        # 人声包络，用来压低配乐
    bed = bus['music'] * (1 - 0.5 * level)[:, None] + bus['sfx'] * (1 - 0.25 * level)[:, None] + wet * 0.9
    bed = bed / (np.max(np.abs(bed)) or 1) * db(5)
    # 压缩：不让个别巨响决定整体音量，细节音效才听得见
    e = lp(np.max(np.abs(bed), 1), 25, 1); thr = db(-14)
    gain = lp(np.where(e > thr, (thr / np.maximum(e, 1e-9)) ** 0.72, 1.0), 30, 1)
    bed = np.tanh(bed * gain[:, None] * 1.1) / 1.1 * db(sheet.get('bed_gain', -7))
    mix = bed + np.stack([vo, vo], 1)
    fade = int(0.4 * SR)
    out = []
    for x in (mix, np.stack([vo, vo], 1), bed):
        x = x[:N].copy(); x[-fade:] *= np.linspace(1, 0, fade)[:, None]; out.append(x)
    out[0] = out[0] / max(1.0, np.max(np.abs(out[0])) / 0.98)
    return out


def levels(voice_stem, bed_stem, window=3.0):
    """每个窗口里人声和垫底声的 RMS（dB）。听不了成品时，至少用它核对配比。"""
    rms = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
    w = int(window * SR)
    return [(i / SR, rms(voice_stem[i:i + w]), rms(bed_stem[i:i + w])) for i in range(0, len(voice_stem), w)]


def main():
    import soundfile as sf
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('mix'); m.add_argument('sheet'); m.add_argument('out'); m.add_argument('--voice'); m.add_argument('--anchors')
    sub.add_parser('list'); d = sub.add_parser('demo'); d.add_argument('out')
    a = ap.parse_args()
    if a.cmd == 'list':
        for name, fn in SOUNDS.items():
            print(f'{name:10s} {fn.__doc__.strip().splitlines()[0]}  参数：{", ".join(fn.__code__.co_varnames[:fn.__code__.co_argcount]) or "无"}')
    elif a.cmd == 'demo':
        sheet = {'duration': 3.0 * len(SOUNDS) + 1, 'cues': [{'at': 0.3 + 3.0 * i, 'sound': n, 'gain': -8, 'args': ({'d': 2.5} if n in ('pad', 'choir', 'braam', 'rumble', 'boom', 'bell') else {})} for i, n in enumerate(SOUNDS)]}
        sf.write(a.out, render(sheet)[0], SR, subtype='PCM_16')
    else:
        sheet = json.load(open(a.sheet, encoding='utf-8'))
        voice = None
        if a.voice:
            voice, sr = sf.read(a.voice)
            if sr != SR: raise SystemExit(f'人声需为 {SR} Hz（voice.py 输出的 voice.wav 已是）')
            voice = voice.mean(1) if voice.ndim == 2 else voice
        anchors = json.load(open(a.anchors)) if a.anchors else None
        mix, vo, bed = render(sheet, voice, anchors)
        os.makedirs(a.out, exist_ok=True)
        for name, x in (('mix.wav', mix), ('stem_voice.wav', vo), ('stem_music_sfx.wav', bed)):
            sf.write(os.path.join(a.out, name), x, SR, subtype='PCM_24')
        for t, v, b in levels(vo[:, 0], bed.mean(1)):
            print(f'{t:5.0f}s  人声 {v:6.1f} dB   音效配乐 {b:6.1f} dB')


if __name__ == '__main__':
    main()
