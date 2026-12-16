#!/usr/bin/env python3
"""后期：成片录好以后的变速、剪段、摆人声、混音、压体积、加封面。都是按“段”处理，内存占用小。

  python3 post.py plan-warp --events 0,6.72,15.66,21.31 --end 24.7 --durs 8.6,4.9,4.9,4.6
  python3 post.py warp 录屏.mp4 输出.mp4 --map 0:0,6.72:8.8,15.66:14.16,21.31:19.16,24.7:24.61 [--start 0]
  python3 post.py vo 配音.mp3 摆放.json 人声.wav --length 591.6
  python3 post.py mix 画面.mp4 人声.wav 音效.wav 输出.mp4 [--sfx-gain -4]
  python3 post.py gaps 成片.mp4 加速.mp4 [--voice 人声.wav] [--min 1.0] [--keep 0.3]
  python3 post.py sections 成片.mp4 输出.mp4 --keep 0-54.3:2,54.3-285.9:1.25,314.9-519.9:1.25
  python3 post.py fit 成片.mp4 输出.mp4 --max-mb 100
  python3 post.py prepend 成片.mp4 封面.png 输出.mp4 --hold 3

plan-warp  录好的画面（四宫格录屏等）里有固定的“事件”：某家完成、切到下一页。每个事件后要说一句话。
           给出事件时刻和每句配音时长，算出变速映射：画面在等台词时放慢，台词短时最多加快到 1/min-factor 倍。
           打印 --map 用的映射和每句该从几秒开始。
warp       按映射分段变速（画面 setpts，音效 atempo 保持音调），事件时刻对齐到映射里的输出时刻。
vo         摆放.json：[[成片时刻, 录音起, 录音止], …]。从整条配音里切出每句，放到新时间线上，两头各 20 ms 淡入淡出。
mix        人声压住音效（sidechain 闪避），再限幅。人声先按 -16 LUFS 归一化，音效按 sfx-gain 降低。
gaps       人声停顿超过 min 秒的地方，两头各留 keep 秒原速，中间 2 倍速（不足 0.8 秒的用 1.5 倍）。
sections   只保留列出的区间，每段可以单独设倍速，没列出的部分剪掉。用来删段落、给片头片尾提速。
fit        两遍编码，把文件压到 max-mb 以内（码率按时长算，留 4% 余量）。
prepend    在开头加一张静帧（封面）停 hold 秒，配静音。

所有分段先编码成中间文件再拼接：直接在一张滤镜图里对整片多次 trim 会把整段画面缓存在内存里。
"""
import argparse, json, os, re, subprocess, tempfile

FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')
FFPROBE = os.environ.get('FFPROBE', 'ffprobe')
V_MID = ['-c:v', 'libx264', '-crf', '16', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', '30']
A_MID = ['-c:a', 'pcm_s16le', '-ar', '48000', '-ac', '2']


def run(args):
    subprocess.run([FFMPEG, '-y', '-v', 'error'] + args, check=True)


def duration(path):
    return float(subprocess.run([FFPROBE, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                                capture_output=True, text=True, check=True).stdout)


def atempo(k):
    """atempo 单个滤镜只接受 0.5–2（旧版 FFmpeg），超出时串联。k>1 是加快。"""
    parts = []
    while k > 2.0:
        parts.append(2.0); k /= 2.0
    while k < 0.5:
        parts.append(0.5); k /= 0.5
    parts.append(k)
    return ','.join(f'atempo={p:.6f}' for p in parts)


def piece(src, a, b, speed, out, fade=0.03):
    """[a, b] 这一段按 speed 倍速编码成中间文件。-ss/-t 放在 -i 前面：按输入时间截取，变速后时长才对。"""
    d = (b - a) / speed
    af = f'asetpts=PTS-STARTPTS,{atempo(speed)},afade=t=in:d={fade},afade=t=out:st={max(0, d - fade - 0.01):.3f}:d={fade},aresample=48000'
    run(['-ss', f'{a:.3f}', '-t', f'{b - a:.3f}', '-i', src, '-vf', f'setpts=(PTS-STARTPTS)/{speed},fps=30', '-af', af] + V_MID + A_MID + [out])
    return d


def join(parts, out, final=True):
    lst = out + '.txt'
    open(lst, 'w').write(''.join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    if final:
        run(['-f', 'concat', '-safe', '0', '-i', lst, '-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
             '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out])
    else:
        run(['-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', out])
    os.remove(lst)


def segments_to_file(src, segs, out):
    """segs: [(a, b, speed)]。分段编码后拼成 out。"""
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for i, (a, b, k) in enumerate(segs):
            p = os.path.join(tmp, f'p{i:04d}.mkv'); piece(src, a, b, k, p); parts.append(p)
        join(parts, out)


def plan_warp(events, end, durs, lead=0.35, after=0.25, min_factor=0.6, tail=0.6):
    """events[k] 处开始第 k 句。返回 ([(输入, 输出)], [每句起点])。"""
    o, starts = [0.0], [lead]
    for k in range(1, len(events)):
        need = starts[-1] + durs[k - 1] + 0.1
        ok = max(o[-1] + (events[k] - events[k - 1]) * min_factor, need - after)
        o.append(round(ok, 2)); starts.append(round(ok + after, 2))
    oe = max(o[-1] + (end - events[-1]) * min_factor, starts[-1] + durs[-1] + tail)
    return list(zip(events + [end], o + [round(oe, 2)])), starts


def parse_map(s):
    return [tuple(map(float, p.split(':'))) for p in s.split(',')]


def warp(src, out, mapping, start=0.0):
    segs = []
    for (i0, o0), (i1, o1) in zip(mapping, mapping[1:]):
        segs.append((start + i0, start + i1, (i1 - i0) / (o1 - o0)))
    segments_to_file(src, segs, out)


def vo(audio, place, out, length, sr=48000, fade=0.02):
    import numpy as np, soundfile as sf
    raw = subprocess.run([FFMPEG, '-v', 'error', '-i', audio, '-ac', '1', '-ar', str(sr), '-af', 'loudnorm=I=-16:TP=-1.5:LRA=9', '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32); y = np.zeros(int(length * sr) + sr, dtype=np.float32)
    n = int(fade * sr); ramp = np.linspace(0, 1, n, dtype=np.float32)
    for at, a, b in place:
        seg = x[int(a * sr):int(b * sr)].copy()
        if len(seg) > 2 * n:
            seg[:n] *= ramp; seg[-n:] *= ramp[::-1]
        i = int(at * sr); y[i:i + len(seg)] += seg[:max(0, len(y) - i)]
    sf.write(out, y[:int(length * sr)], sr)


def mix(video, voice, sfx, out, sfx_gain=-4.0):
    fc = (f'[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0,asplit=2[v1][v2];[2:a]aresample=48000,volume={sfx_gain}dB[s];'
          '[s][v1]sidechaincompress=threshold=0.02:ratio=5:attack=15:release=350[sd];'
          '[sd][v2]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.9:level=disabled[a]')
    run(['-i', video, '-i', voice, '-i', sfx, '-filter_complex', fc, '-map', '0:v', '-map', '[a]', '-c:v', 'copy',
         '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out])


def silences(path, noise=-45, min_len=1.0):
    err = subprocess.run([FFMPEG, '-hide_banner', '-i', path, '-vn', '-af', f'silencedetect=noise={noise}dB:d={min_len}', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    st = [float(v) for v in re.findall(r'silence_start: ([\d.]+)', err)]
    en = [float(v) for v in re.findall(r'silence_end: ([\d.]+)', err)]
    return list(zip(st, en))


def plan_gaps(gaps, total, keep=0.3, fast=2.0, short=1.5, short_below=0.8):
    segs, t = [], 0.0
    for s, e in gaps:
        a, b = s + keep, e - keep
        if b - a < 0.5:
            continue
        if a > t:
            segs.append((t, a, 1.0))
        segs.append((a, b, fast if b - a >= short_below else short)); t = b
    if total > t:
        segs.append((t, total, 1.0))
    return segs


def parse_keep(s):
    out = []
    for p in s.split(','):
        rng, _, k = p.partition(':')
        a, b = rng.split('-')
        out.append((float(a), float(b), float(k or 1)))
    return out


def fit(src, out, max_mb, audio_k=128, preset='fast'):
    d = duration(src)
    vk = int(max_mb * 8 * 1024 * 0.96 / d - audio_k)
    if vk < 300:
        raise SystemExit(f'{max_mb} MB 装不下 {d:.0f} 秒的 1080p，算出的视频码率只有 {vk} kbps')
    log = tempfile.mktemp()
    common = ['-i', src, '-c:v', 'libx264', '-preset', preset, '-b:v', f'{vk}k', '-maxrate', f'{vk * 2}k', '-bufsize', f'{vk * 4}k',
              '-pix_fmt', 'yuv420p', '-passlogfile', log]
    run(common + ['-pass', '1', '-an', '-f', 'mp4', os.devnull])
    run(common + ['-pass', '2', '-c:a', 'aac', '-b:a', f'{audio_k}k', '-movflags', '+faststart', out])
    for f in os.listdir(os.path.dirname(log)):
        if f.startswith(os.path.basename(log)):
            os.remove(os.path.join(os.path.dirname(log), f))
    return vk


def prepend(src, image, out, hold=3.0):
    with tempfile.TemporaryDirectory() as tmp:
        still = os.path.join(tmp, 'still.mkv'); body = os.path.join(tmp, 'body.mkv')
        run(['-framerate', '30', '-loop', '1', '-t', str(hold), '-i', image, '-f', 'lavfi', '-t', str(hold), '-i', 'anullsrc=r=48000:cl=stereo',
             '-vf', 'scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p'] + V_MID + A_MID + ['-shortest', still])
        piece(src, 0, duration(src), 1.0, body, fade=0.005)
        join([still, body], out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('plan-warp'); p.add_argument('--events', required=True); p.add_argument('--end', type=float, required=True)
    p.add_argument('--durs', required=True); p.add_argument('--min-factor', type=float, default=0.6)
    w = sub.add_parser('warp'); w.add_argument('src'); w.add_argument('out'); w.add_argument('--map', required=True); w.add_argument('--start', type=float, default=0)
    v = sub.add_parser('vo'); v.add_argument('audio'); v.add_argument('place'); v.add_argument('out'); v.add_argument('--length', type=float, required=True)
    m = sub.add_parser('mix'); m.add_argument('video'); m.add_argument('voice'); m.add_argument('sfx'); m.add_argument('out'); m.add_argument('--sfx-gain', type=float, default=-4)
    g = sub.add_parser('gaps'); g.add_argument('src'); g.add_argument('out'); g.add_argument('--voice'); g.add_argument('--min', type=float, default=1.0)
    g.add_argument('--keep', type=float, default=0.3)
    s = sub.add_parser('sections'); s.add_argument('src'); s.add_argument('out'); s.add_argument('--keep', required=True)
    f = sub.add_parser('fit'); f.add_argument('src'); f.add_argument('out'); f.add_argument('--max-mb', type=float, default=100); f.add_argument('--audio-k', type=int, default=128)
    r = sub.add_parser('prepend'); r.add_argument('src'); r.add_argument('image'); r.add_argument('out'); r.add_argument('--hold', type=float, default=3)
    a = ap.parse_args()
    if a.cmd == 'plan-warp':
        mp, starts = plan_warp([float(x) for x in a.events.split(',')], a.end, [float(x) for x in a.durs.split(',')], min_factor=a.min_factor)
        print('--map ' + ','.join(f'{i:g}:{o:g}' for i, o in mp)); print('每句起点', starts)
    elif a.cmd == 'warp':
        warp(a.src, a.out, parse_map(a.map), a.start)
    elif a.cmd == 'vo':
        vo(a.audio, json.load(open(a.place)), a.out, a.length)
    elif a.cmd == 'mix':
        mix(a.video, a.voice, a.sfx, a.out, a.sfx_gain)
    elif a.cmd == 'gaps':
        segs = plan_gaps(silences(a.voice or a.src, min_len=a.min), duration(a.src), a.keep)
        saved = sum((b - x) * (1 - 1 / k) for x, b, k in segs)
        print(f'{sum(k > 1 for *_, k in segs)} 处停顿加速，省 {saved:.1f} 秒'); segments_to_file(a.src, segs, a.out)
    elif a.cmd == 'sections':
        segments_to_file(a.src, parse_keep(a.keep), a.out)
    elif a.cmd == 'fit':
        print('视频码率', fit(a.src, a.out, a.max_mb, a.audio_k), 'kbps')
    else:
        prepend(a.src, a.image, a.out, a.hold)
    if a.cmd not in ('plan-warp',) and os.path.exists(getattr(a, 'out', '')):
        print(a.out, f'{duration(a.out):.2f}s', f'{os.path.getsize(a.out) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
