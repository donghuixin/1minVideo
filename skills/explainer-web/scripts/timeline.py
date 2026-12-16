#!/usr/bin/env python3
"""口播稿驱动的时间线：画面跟着每一句话走，适合点评、讲解这类“说到哪、画面指到哪”的片段。

  python3 timeline.py build 台词.json 页面目录 [--dur 时长.json] [--rate 8.3] [--lead 0.9] [--gap 0.45] [--section-gap 0.9] [--tail 2.6]
  python3 timeline.py durations 对齐结果.json 台词.json 时长.json 片段.json [--first 14] [--pre 0.05] [--post 0.12] [--silent A2=1.0,A3=1.4]

台词.json：[["S1", "A1", "第一句"], ["S1", "A2", "第二句"], ["S2", "B1", …], …]，即 [小节, 键, 文字]。
  小节决定镜头：同一小节的句子属于同一个镜头函数；换小节时多停 section-gap 秒。
  键给 story.js 用：L('B2') 是这句开始的秒数，动画写成 seg(t, L('B2'), L('B2') + 0.6)。

build      先用字数估算每句时长（默认每秒 8.3 字，英文词、数字按读音折算），出无声样片；
           录好配音后加 --dur，换成每句的实测时长，重新 build、重新录制，画面就和配音严丝合缝。
           输出 timeline.js（const TL = {lines, total, T, SS, shots}）、timeline.json、captions.srt。
durations  把 asr_align.py match 的结果（整条配音里每句的起止）切成这一段的时长表和配音片段表。
           --first 是这一段第一句在整份口播稿里的行号；--silent 给录音里没有的句子一个无声时长（只留画面）。
           片段表 [[键, 录音起, 录音止], …] 交给 post.py vo 按新时间线摆放人声。
"""
import argparse, json, math, os, re

WORDS = {'Claude': 2, 'GPT': 3, 'Gemini': 3, 'EDA': 3, 'PCB': 3, 'AI': 2, 'USB': 3, 'API': 3, 'token': 2, 'Skill': 1, 'skill': 1, 'Python': 2}


def spoken(s, rate=8.3):
    """按读音估一句话的秒数：汉字 1 拍，英文词查表或按长度折算，数字逐位读，标点加停顿。"""
    n = pause = 0.0
    for tok in re.findall(r'[A-Za-z]+|\d+(?:\.\d+)?|[一-鿿]|[，、：；。！？]', s):
        if re.match(r'[A-Za-z]', tok):
            n += WORDS.get(tok, len(tok) if tok.isupper() else max(1, math.ceil(len(tok) / 2.5)))
        elif re.match(r'\d', tok):
            n += len(tok.replace('.', '')) + tok.count('.')
        elif tok in '，、：；':
            pause += 0.08
        elif tok in '。！？':
            pause += 0.15
        else:
            n += 1
    return n / rate + pause


def build(lines, dur=None, rate=8.3, lead=0.9, gap=0.45, section_gap=0.9, tail=2.6):
    dur = dur or {}
    out, t, prev = [], lead, None
    for sec, key, text in lines:
        if prev and sec != prev:
            t += section_gap
        d = dur[key] if key in dur else spoken(text, rate)
        out.append(dict(sec=sec, key=key, text=text, t0=round(t, 2), t1=round(t + d, 2)))
        t += d + gap; prev = sec
    total = round(t + tail, 2)
    T = {l['key']: l['t0'] for l in out}
    SS = {}
    for l in out:
        SS.setdefault(l['sec'], round(max(0.0, l['t0'] - 0.4), 2) if SS else 0.0)
    return dict(lines=out, total=total, T=T, SS=SS, shots=[[k, v] for k, v in SS.items()])


def srt(lines):
    def ts(x):
        ms = int(round(x * 1000)); return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'
    return ''.join(f"{i}\n{ts(l['t0'])} --> {ts(l['t1'])}\n{l['text']}\n\n" for i, l in enumerate([l for l in lines if l['text']], 1))


def durations(aligned, lines, first=0, pre=0.05, post=0.12, silent=None):
    """aligned：asr_align.py match 的输出；lines：这一段的台词表。返回 ({键: 秒}, [[键, 录音起, 录音止], …])。"""
    silent = silent or {}
    by_i = {r['i']: r for r in aligned}
    dur, clips = {}, []
    for j, (_, key, _) in enumerate(lines):
        r = by_i.get(first + j)
        if key in silent or r is None or r.get('t0') is None:
            dur[key] = silent.get(key, 0.0); continue
        a, b = r['t0'] - pre, r['t1'] + post
        dur[key] = round(b - a, 2); clips.append([key, round(a, 3), round(b, 3)])
    return dur, clips


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build'); b.add_argument('lines'); b.add_argument('outdir'); b.add_argument('--dur')
    for k, v in (('rate', 8.3), ('lead', 0.9), ('gap', 0.45), ('section-gap', 0.9), ('tail', 2.6)):
        b.add_argument('--' + k, type=float, default=v)
    d = sub.add_parser('durations'); d.add_argument('aligned'); d.add_argument('lines'); d.add_argument('dur_out'); d.add_argument('clips_out')
    d.add_argument('--first', type=int, default=0); d.add_argument('--pre', type=float, default=0.05); d.add_argument('--post', type=float, default=0.12)
    d.add_argument('--silent', default='')
    a = ap.parse_args()
    lines = json.load(open(a.lines, encoding='utf-8'))
    if a.cmd == 'build':
        tl = build(lines, json.load(open(a.dur)) if a.dur else None, a.rate, a.lead, a.gap, a.section_gap, a.tail)
        os.makedirs(a.outdir, exist_ok=True)
        open(os.path.join(a.outdir, 'timeline.js'), 'w').write('const TL = ' + json.dumps(tl, ensure_ascii=False) + ';\n')
        json.dump(tl, open(os.path.join(a.outdir, 'timeline.json'), 'w'), ensure_ascii=False, indent=1)
        open(os.path.join(a.outdir, 'captions.srt'), 'w').write(srt(tl['lines']))
        print('total', tl['total'], 'sections', tl['SS'])
    else:
        silent = {k: float(v) for k, v in (p.split('=') for p in a.silent.split(',') if p)}
        dur, clips = durations(json.load(open(a.aligned)), lines, a.first, a.pre, a.post, silent)
        json.dump(dur, open(a.dur_out, 'w'), ensure_ascii=False); json.dump(clips, open(a.clips_out, 'w'), ensure_ascii=False)
        print(f'{len(clips)} 句有录音，{len(lines) - len(clips)} 句无声')


if __name__ == '__main__':
    main()
