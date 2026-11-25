#!/usr/bin/env python3
"""让画面跟着配音走：找出录音里每句话的起止，生成时间锚点和字幕。

  python3 voice.py align 录音.mp3 cues.json 输出目录 [--speed 1.06] [--lead 0.8] [--tail 4] [--narration-end 60]

cues.json 是按顺序排的口播稿，每句写它在“设计时间线”上的起点（story.js 里 SHOTS 用的时间）：
  [{"text": "马克思说过……", "design": 0.6}, {"text": "比过去一切世代……", "design": 4.6}, ...]

输出：
  anchors.json   [[配音时间, 设计时间], ...]  → 贴进 story.js 的 ANCHORS，画面自动随配音伸缩
  captions.json  [[起, 止, 文字], ...]        → 贴进 story.js 的 CAPTIONS
  captions.srt   外挂字幕
  segments.json  每句在原录音里的起止秒数，改词、补录、拼接时用
  voice.wav      加速并补好片头留白后的人声（48 kHz 单声道），交给 sound.py 混音

做法：用 ffmpeg 找静音，把录音切成小段，再按“每句字数”把相邻小段合并成句（动态规划）。
不需要语音识别；但如果朗读时改了词，先核对 segments.json，必要时手动改 cues.json。
"""
import argparse, json, os, re, subprocess

FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')


def probe_duration(path):
    out = subprocess.run([FFMPEG, '-hide_banner', '-i', path, '-f', 'null', '-'], capture_output=True, text=True).stderr
    h, m, s = re.findall(r'time=(\d+):(\d+):([\d.]+)', out)[-1]
    return int(h) * 3600 + int(m) * 60 + float(s)


def speech_spans(path, noise_db=-38, min_silence=0.18):
    """返回 [(起, 止), ...]：录音里有人声的小段。"""
    err = subprocess.run([FFMPEG, '-hide_banner', '-i', path, '-af', f'silencedetect=noise={noise_db}dB:d={min_silence}', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    events = re.findall(r'silence_(start|end): ([\d.]+)', err)
    return spans_from_events(events, probe_duration(path))


def spans_from_events(events, total, min_len=0.15):
    spans, cur = [], 0.0
    for kind, v in events:
        v = float(v)
        if kind == 'start':
            spans.append((cur, v))
        else:
            cur = v
    spans.append((cur, total))
    return [(a, b) for a, b in spans if b - a > min_len]


def count_chars(text):
    """可读出来的字数：汉字每字算 1，连续的字母数字算 1.5（一个英文词大约一个半字的时长）。"""
    return len(re.findall(r'[一-鿿]', text)) + 1.5 * len(re.findall(r'[A-Za-z0-9]+', text))


def group(spans, weights):
    """把连续的语音小段分成 len(weights) 组，使每组时长尽量与该句字数成正比。返回每组的 (起, 止)。"""
    m, n = len(spans), len(weights)
    if m < n:
        raise ValueError(f'录音只切出 {m} 段，但稿子有 {n} 句；调低 --min-silence 或合并稿子里的短句')
    dur = [b - a for a, b in spans]
    rate = sum(dur) / sum(weights)
    pre = [0.0]
    for d in dur:
        pre.append(pre[-1] + d)
    INF = float('inf')
    cost = [[INF] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(1, n + 1):
        for j in range(i, m - (n - i) + 1):
            for k in range(i - 1, j):
                if cost[i - 1][k] == INF:
                    continue
                c = cost[i - 1][k] + (pre[j] - pre[k] - rate * weights[i - 1]) ** 2
                if c < cost[i][j]:
                    cost[i][j], back[i][j] = c, k
    out, j = [], m
    for i in range(n, 0, -1):
        k = back[i][j]
        out.append((spans[k][0], spans[j - 1][1]))
        j = k
    return out[::-1]


def build(cues, sentence_spans, speed=1.0, lead=0.8, tail=4.0, narration_end=None):
    """生成锚点和字幕。配音时间 = lead + 原录音时间 / speed。
    narration_end：最后一句说完时对应的设计时间（默认按最后一句的时长推算）；tail：其后无人声的收尾秒数。"""
    to_new = lambda v: lead + v / speed
    anchors = [[0.0, 0.0]] + [[round(to_new(a), 3), c['design']] for c, (a, _) in zip(cues, sentence_spans) if c['design'] > 0]
    last_a, last_b = sentence_spans[-1]
    end_design = narration_end if narration_end is not None else cues[-1]['design'] + (last_b - last_a) / speed
    anchors.append([round(to_new(last_b), 3), round(end_design, 3)])
    if tail > 0:
        anchors.append([round(to_new(last_b) + tail, 3), round(end_design + tail, 3)])
    for (n0, o0), (n1, o1) in zip(anchors, anchors[1:]):
        if n1 <= n0 or o1 < o0:
            raise ValueError(f'锚点不是单调递增的：{[n0, o0]} → {[n1, o1]}；检查 cues.json 的顺序和 design 时间')
    captions = [[round(to_new(a), 2), round(to_new(b) + 0.15, 2), c['text']] for c, (a, b) in zip(cues, sentence_spans)]
    return anchors, captions


def srt(captions):
    f = lambda s: f'{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(round(s % 1 * 1000)) % 1000:03d}'
    return '\n'.join(f'{i + 1}\n{f(a)} --> {f(b)}\n{t}\n' for i, (a, b, t) in enumerate(captions))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('align'); a.add_argument('audio'); a.add_argument('cues'); a.add_argument('out')
    a.add_argument('--speed', type=float, default=1.0); a.add_argument('--lead', type=float, default=0.8); a.add_argument('--tail', type=float, default=4.0)
    a.add_argument('--narration-end', type=float); a.add_argument('--noise', type=float, default=-38); a.add_argument('--min-silence', type=float, default=0.18)
    args = ap.parse_args()
    cues = json.load(open(args.cues, encoding='utf-8'))
    spans = speech_spans(args.audio, args.noise, args.min_silence)
    sentences = group(spans, [count_chars(c['text']) for c in cues])
    anchors, captions = build(cues, sentences, args.speed, args.lead, args.tail, args.narration_end)
    os.makedirs(args.out, exist_ok=True)
    dump = lambda name, obj: json.dump(obj, open(os.path.join(args.out, name), 'w', encoding='utf-8'), ensure_ascii=False)
    dump('anchors.json', anchors); dump('captions.json', captions)
    dump('segments.json', [{'text': c['text'], 'start': round(a, 2), 'end': round(b, 2)} for c, (a, b) in zip(cues, sentences)])
    open(os.path.join(args.out, 'captions.srt'), 'w', encoding='utf-8').write(srt(captions))
    delay = int(args.lead * 1000)
    subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-i', args.audio, '-af', f'atempo={args.speed},adelay={delay},aresample=48000', '-ac', '1',
                    os.path.join(args.out, 'voice.wav')], check=True)
    for c, (s0, s1) in zip(cues, sentences):
        print(f'{s0:7.2f} {s1:7.2f}  {c["text"]}')
    print(f'成片时长约 {anchors[-1][0]:.1f} 秒')


if __name__ == '__main__':
    main()
