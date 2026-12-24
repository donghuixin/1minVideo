#!/usr/bin/env python3
"""找底鼓拍点，把板子事件排到拍子上，出逐拍时间表。

  python3 beats.py detect 歌.wav beats.json [--bpm 120] [--start 0] [--end 60] [--meter 4]
  python3 beats.py plan beats.json events.json timeline.json [--table 时间表.md]
          [--lead-beats 4] [--rest-every 4] [--progress 20,97] [--thresholds 50,80] [--tail-beats 6]
  python3 beats.py snap beats.json 1.02,3.4,7.77 [--heavy]      # 把设计时间吸到最近的拍（或重拍）

detect：40–160 Hz 底鼓能量的起伏 → 自相关估 BPM → 拍网格对齐到最强的底鼓 → 选出小节第一拍。
        输出 {bpm, beats, downbeats, strength, accents}；accents 可手工追加（秒），plan 当重拍用。
plan：  重事件只落重拍（小节第一拍或 accents），轻事件落普通拍；每连续 rest-every 个轻事件留一拍空；
        重拍默认是每小节第 1、3 拍（--accent-every 2）；进度条按事件工作量累计，跨过阈值的那一拍标 color_change。排不下时合并相邻同类轻事件。
WAV 直接读；其他格式用 FFmpeg（环境变量 FFMPEG 可指定路径）先解码。
"""
import argparse, json, math, os, subprocess, sys, tempfile, wave

import numpy as np


# ---------- 读音频 ----------

def read_audio(path):
    tmp = None
    if not path.lower().endswith('.wav'):
        fd, tmp = tempfile.mkstemp(suffix='.wav'); os.close(fd)
        ff = os.environ.get('FFMPEG', 'ffmpeg')
        if not os.path.exists(ff):
            try:
                import imageio_ffmpeg
                ff = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                pass
        subprocess.run([ff, '-v', 'error', '-y', '-i', path, '-ac', '1', '-ar', '22050', '-c:a', 'pcm_s16le', tmp], check=True)
        path = tmp
    try:
        with wave.open(path) as w:
            sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            raw = w.readframes(n)
    finally:
        if tmp:
            os.remove(tmp)
    if sw == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
    elif sw == 2:
        x = np.frombuffer(raw, '<i2').astype(np.float32) / 32768
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        x = ((b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)) << 8 >> 8) / 8388608.0
    else:
        x = np.frombuffer(raw, '<i4').astype(np.float32) / 2147483648.0
    x = np.asarray(x, np.float32).reshape(-1, ch).mean(axis=1)
    return x, sr


def write_wav(path, x, sr):
    y = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'w') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes())


# ---------- 拍点 ----------

def onset_envelope(x, sr, lo=40.0, hi=160.0, hop=None):
    hop = hop or max(1, int(round(sr * 0.01)))          # 10 ms 一帧
    n_fft = 1 << int(math.ceil(math.log2(sr * 0.08)))   # 约 80 ms 窗，低频分辨率够
    if len(x) < n_fft:
        x = np.pad(x, (0, n_fft - len(x)))
    frames = 1 + (len(x) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(x[idx] * np.hanning(n_fft), axis=1))
    f = np.fft.rfftfreq(n_fft, 1.0 / sr)
    band = np.log1p(100 * spec[:, (f >= lo) & (f <= hi)].sum(axis=1))
    on = np.maximum(0, np.diff(band, prepend=band[0]))
    if on.max() > 0:
        on = on / on.max()
    return on, hop / sr, n_fft / 2.0 / sr               # 第 i 帧对应窗中心：i * hop / sr + 半窗


def estimate_bpm(on, fps, lo=70, hi=180):
    on = on - on.mean()
    ac = np.correlate(on, on, 'full')[len(on) - 1:]
    best, bpm = -1e9, 120.0
    for b in np.arange(lo, hi + 0.01, 0.25):
        lag = 60.0 * fps / b
        i = int(lag); fr = lag - i
        if i + 1 >= len(ac):
            continue
        v = ac[i] * (1 - fr) + ac[i + 1] * fr
        v *= math.exp(-0.5 * (math.log2(b / 120.0) / 0.9) ** 2)   # 轻微偏向 120 附近，避免倍频
        if v > best:
            best, bpm = v, b
    return float(bpm)


def band_envelope(x, sr, lo=40.0, hi=160.0):
    """底鼓频段的时域包络（1 ms 一点），用来把拍点精确到起音时刻。"""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    X[(f < lo) | (f > hi)] = 0
    y = np.abs(np.fft.irfft(X, len(x)))
    step = max(1, sr // 1000)
    n = len(y) // step
    env = y[: n * step].reshape(n, step).max(axis=1)
    k = np.ones(5) / 5
    return np.convolve(env, k, 'same'), step / sr


def refine_attacks(x, sr, times, strength):
    """在每个粗拍点前 60 ms 到后 120 ms 内找包络上升最快处，强拍做线性回归，得到等间隔的精确拍点。"""
    if len(times) < 4:
        return times
    env, dt = band_envelope(x, sr)
    d = np.diff(env, prepend=env[0])
    idx, att = [], []
    for k, (t, s) in enumerate(zip(times, strength)):
        if s < 0.3:
            continue
        a, b = int((t - 0.06) / dt), int((t + 0.12) / dt)
        a, b = max(0, a), min(len(d), b)
        if b - a < 3:
            continue
        att.append((a + int(np.argmax(d[a:b]))) * dt); idx.append(k)
    if len(idx) < 4:
        return times
    k = np.array(idx, float)
    per, ph = np.polyfit(k, np.array(att), 1)
    med = np.median(np.diff(times))
    if abs(per - med) > 0.02 * med:
        return times
    return ph + per * np.arange(len(times))


def detect(x, sr, bpm=None, start=0.0, end=None, meter=4):
    on, dt, offset = onset_envelope(x, sr)
    fps = 1.0 / dt
    s0 = int(start * fps); s1 = int(end * fps) if end else len(on)
    seg = on[s0:s1]
    bpm = float(bpm) if bpm else estimate_bpm(seg, fps)
    period = 60.0 * fps / bpm
    best, phase = -1.0, 0.0
    for ph in np.arange(0, period, 0.5):
        k = np.arange(ph, len(seg), period).round().astype(int)
        k = k[k < len(seg)]
        sc = seg[k].sum()
        if sc > best:
            best, phase = sc, ph
    pos = np.arange(phase, len(seg), period)
    # 细调：每拍在 ±15% 拍长内找最近的底鼓峰，用强拍做线性回归，修正 BPM 的小数和相位
    win = max(2, int(period * 0.15))
    idx, peaks, wts = [], [], []
    for k, p in enumerate(pos):
        a, b = max(0, int(p) - win), min(len(seg), int(p) + win + 1)
        if b - a < 2:
            continue
        j = a + int(np.argmax(seg[a:b]))
        if seg[j] > 0.2:
            idx.append(k); peaks.append(j); wts.append(seg[j])
    if len(idx) >= 4:
        k, y, w = np.array(idx, float), np.array(peaks, float), np.array(wts)
        A = np.vstack([k, np.ones_like(k)]).T * w[:, None]
        (per, ph), *_ = np.linalg.lstsq(A, y * w, rcond=None)
        if abs(per - period) < 0.05 * period:
            period, phase = float(per), float(ph)
            while phase - period >= 0:
                phase -= period
            while phase < 0:
                phase += period
            pos = np.arange(phase, len(seg), period)
            bpm = 60.0 * fps / period
    strength = []
    for p in pos:
        a, b = max(0, int(p) - 3), min(len(seg), int(p) + 4)
        strength.append(float(seg[a:b].max()) if b > a else 0.0)
    strength = np.array(strength)
    if strength.max() > 0:
        strength = strength / strength.max()
    times = np.array([(s0 + p) * dt + offset for p in pos])
    times = refine_attacks(x, sr, times, strength)
    beats = [round(float(t), 3) for t in times]
    if len(times) > 1:
        bpm = 60.0 / float(np.median(np.diff(times)))
    off = int(np.argmax([strength[i::meter].mean() if len(strength[i::meter]) else 0 for i in range(meter)]))
    downbeats = beats[off::meter]
    return dict(bpm=round(bpm, 2), meter=meter, beats=beats, downbeats=downbeats,
                strength=[round(float(s), 3) for s in strength], accents=[])


# ---------- 排事件 ----------

def heavy_flags(bt, every=None):
    """重拍：小节第一拍，加上从它起每 every 拍一个（4/4 拍里 every=2 就是第 1、3 拍），再加 accents。"""
    beats = bt['beats']
    heavy = [False] * len(beats)
    down = set(round(d, 3) for d in bt.get('downbeats', []))
    first = next((i for i, b in enumerate(beats) if round(b, 3) in down), 0)
    every = every or bt.get('meter', 4)
    for i, b in enumerate(beats):
        if round(b, 3) in down or (i - first) % every == 0:
            heavy[i] = True
    for a in bt.get('accents', []):
        if beats:
            i = min(range(len(beats)), key=lambda j: abs(beats[j] - a))
            heavy[i] = True
    return heavy


def simulate(events, heavy, lead, rest_every):
    """返回 (每个事件的拍号, 空拍列表)，排不下返回 None。"""
    n = len(heavy)
    i, run, out, rests = lead, 0, [], []
    for e in events:
        if e['weight'] == 'heavy':
            while i < n and not heavy[i]:
                i += 1
            run = 0
        else:
            if rest_every and run >= rest_every:
                while i < n and heavy[i]:
                    i += 1
                if i < n:
                    rests.append(i)
                i += 1; run = 0
            while i < n and heavy[i]:
                i += 1
            run += 1
        if i >= n:
            return None
        out.append(i)
        i += 1
    return out, rests


def merge_once(events):
    best = None
    for k in range(len(events) - 1):
        a, b = events[k], events[k + 1]
        if a['weight'] == b['weight'] == 'light' and a['kind'] == b['kind'] and a.get('layer') == b.get('layer'):
            size = len(a['items']) + len(b['items'])
            if best is None or size < best[0]:
                best = (size, k)
    if best is None:
        return False
    k = best[1]
    a, b = events[k], events[k + 1]
    a = dict(a, items=a['items'] + b['items'], work=a['work'] + b['work'],
             label=a['label'].split('（')[0].split(' 第 ')[0] + f'（合并 {len(a["items"]) + len(b["items"])} 个）')
    events[k:k + 2] = [a]
    return True


def plan(bt, ev, lead_beats=4, rest_every=4, progress=(20, 97), thresholds=(50, 80), tail_beats=6, accent_every=2):
    events = [dict(e) for e in ev['events']]
    beats = bt['beats']
    if not beats:
        raise SystemExit('beats.json 里没有拍点')
    heavy = heavy_flags(bt, accent_every)
    merged = 0
    res = simulate(events, heavy, lead_beats, rest_every)
    while res is None and merge_once(events):
        merged += 1
        res = simulate(events, heavy, lead_beats, rest_every)
    if res is None and rest_every:
        res = simulate(events, heavy, lead_beats, 0)
    if res is None:
        need = len(events)
        raise SystemExit(f'拍子不够：{need} 个事件排不进 {len(beats) - lead_beats} 拍。换更长的歌、调大 --batch，或减小 --lead-beats')
    slots, rests = res
    total = float(sum(max(1, e['work']) for e in events))
    p0, p1 = progress
    cum, stage = 0.0, 0
    out = []
    for e, b in zip(events, slots):
        v0 = p0 + (p1 - p0) * cum / total
        cum += max(1, e['work'])
        v1 = p0 + (p1 - p0) * cum / total
        st = sum(v1 >= th for th in thresholds)
        out.append(dict(e, beat=b, t=beats[b], heavy_beat=heavy[b], progress_from=round(v0, 1),
                        progress_to=round(v1, 1), stage=st, color_change=st > stage))
        stage = st
    beat_dur = 60.0 / bt['bpm']
    last = slots[-1] + tail_beats
    end = beats[last] if last < len(beats) else beats[-1] + beat_dur * (last - len(beats) + 1)
    return dict(bpm=bt['bpm'], beat_dur=round(beat_dur, 4), beats=beats, heavy=heavy, lead_beats=lead_beats,
                start=beats[lead_beats] if lead_beats < len(beats) else 0.0, end=round(end, 3), rests=rests,
                progress=list(progress), thresholds=list(thresholds), merged=merged,
                main=ev.get('main'), signal=ev.get('signal', []), events=out)


def table(tl):
    rows = ['| 拍 | 时间 | 重拍 | 这一拍做什么 | 进度条 |', '|---|---|---|---|---|']
    by_beat = {e['beat']: e for e in tl['events']}
    rests = set(tl['rests'])
    last = tl['events'][-1]['beat'] if tl['events'] else 0
    for i in range(0, last + 1):
        t = f'{tl["beats"][i]:.3f}'
        h = '●' if tl['heavy'][i] else ''
        if i < tl['lead_beats']:
            rows.append(f'| {i} | {t} | {h} | 开头：冲突与立规则 | |')
        elif i in by_beat:
            e = by_beat[i]
            bar = f'{e["progress_from"]:.0f} → {e["progress_to"]:.0f}%' + ('（变色）' if e['color_change'] else '')
            rows.append(f'| {i} | {t} | {h} | {e["label"]} | {bar} |')
        elif i in rests:
            rows.append(f'| {i} | {t} | {h} | （空拍：让上一个动作落地） | |')
        else:
            rows.append(f'| {i} | {t} | {h} | ↳ 上一个动作继续 | |')
    rows.append(f'\n结尾：{tl["end"]:.3f} 秒（音乐停，只留音效）。BPM {tl["bpm"]}，{len(tl["events"])} 个事件，合并 {tl["merged"]} 次。')
    return '\n'.join(rows) + '\n'


def snap(bt, times, heavy_only=False):
    beats = bt['beats']
    hv = heavy_flags(bt, bt.get('meter', 4))
    cand = [b for b, h in zip(beats, hv) if h or not heavy_only]
    return [min(cand, key=lambda b: abs(b - t)) for t in times]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('detect'); d.add_argument('audio'); d.add_argument('out')
    d.add_argument('--bpm', type=float); d.add_argument('--start', type=float, default=0.0)
    d.add_argument('--end', type=float); d.add_argument('--meter', type=int, default=4)
    p = sub.add_parser('plan'); p.add_argument('beats'); p.add_argument('events'); p.add_argument('out')
    p.add_argument('--table'); p.add_argument('--lead-beats', type=int, default=4)
    p.add_argument('--rest-every', type=int, default=4); p.add_argument('--progress', default='20,97')
    p.add_argument('--thresholds', default='50,80'); p.add_argument('--tail-beats', type=int, default=6)
    p.add_argument('--accent-every', type=int, default=2, help='每几拍算一个重拍（从小节第一拍起）；4 = 只有小节第一拍')
    s = sub.add_parser('snap'); s.add_argument('beats'); s.add_argument('times'); s.add_argument('--heavy', action='store_true')
    a = ap.parse_args()
    if a.cmd == 'detect':
        x, sr = read_audio(a.audio)
        res = detect(x, sr, a.bpm, a.start, a.end, a.meter)
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(res, f, indent=1)
        print(f'BPM {res["bpm"]}，{len(res["beats"])} 拍，{len(res["downbeats"])} 个小节第一拍 → {a.out}')
    elif a.cmd == 'plan':
        with open(a.beats, encoding='utf-8') as fb, open(a.events, encoding='utf-8') as fe:
            bt, ev = json.load(fb), json.load(fe)
        nums = lambda s: tuple(float(v) for v in s.split(',') if v)
        tl = plan(bt, ev, a.lead_beats, a.rest_every, nums(a.progress), nums(a.thresholds), a.tail_beats, a.accent_every)
        with open(a.out, 'w', encoding='utf-8') as fo:
            json.dump(tl, fo, ensure_ascii=False, indent=1)
        if a.table:
            with open(a.table, 'w', encoding='utf-8') as ft:
                ft.write(table(tl))
        print(f'{len(tl["events"])} 个事件排进第 {tl["lead_beats"]}–{tl["events"][-1]["beat"]} 拍，'
              f'空拍 {len(tl["rests"])}，合并 {tl["merged"]} 次，全片 {tl["end"]:.2f} 秒 → {a.out}')
    else:
        with open(a.beats, encoding='utf-8') as fb:
            bt = json.load(fb)
        print(','.join(f'{t:.3f}' for t in snap(bt, [float(v) for v in a.times.split(',')], a.heavy)))


if __name__ == '__main__':
    main()
