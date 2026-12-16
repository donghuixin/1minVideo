#!/usr/bin/env python3
"""用语音识别把配音逐句对到口播稿上。配音和稿子对不齐（漏读、多读、改词）时用它，比 voice.py 的按字数估算稳。

  python3 asr_align.py transcribe 配音.mp3 segments.json [--model 模型目录] [--noise -40] [--min-silence 0.2]
  python3 asr_align.py match segments.json 口播稿.txt lines.json [--report]
  python3 asr_align.py cut 配音.mp3 --start 363.3 --end 367.2 --before 连上 [--model 模型目录]

transcribe  用 ffmpeg 找静音把录音切成小段，每段交给离线识别模型，得到 [{a, b, text}]。
match       口播稿一行一句。按汉字序列把识别结果与稿子做最长公共子序列对齐，
            输出每句在录音里的起止 {i, t0, t1, cov, text}；cov 是这句有多少字在录音里找到了。
            --report 列出三类需要人看的地方：漏读的句子（cov 低）、多读的段（稿子里没有，常见是把小节标题、
            时间码也念了进去）、以英文名开头的句子（名字常单独成段，起点可能要往前挪一段）。
cut         一段录音里两句话之间没有停顿时，找出某个词读完的时刻，用来把一段切成两段。

识别模型：sherpa-onnx 的中文 Paraformer（约 78 MB，本地离线运行，不上传录音）。
  pip install sherpa-onnx soundfile
  下载 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-paraformer-zh-small-2024-03-09.tar.bz2
  解压后用 --model 指向该目录，或设环境变量 ASR_MODEL。
match 不需要模型，可以对任何来源的分段文字（剪映导出的字幕、别的识别工具）使用。
"""
import argparse, difflib, json, os, re, subprocess, sys

FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')
CJK = re.compile(r'[一-鿿]')


def silences(path, noise=-40, min_silence=0.2):
    err = subprocess.run([FFMPEG, '-hide_banner', '-i', path, '-af', f'silencedetect=noise={noise}dB:d={min_silence}', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    total = re.findall(r'time=(\d+):(\d+):([\d.]+)', err)[-1]
    total = int(total[0]) * 3600 + int(total[1]) * 60 + float(total[2])
    spans, cur = [], 0.0
    for kind, v in re.findall(r'silence_(start|end): ([\d.]+)', err):
        if kind == 'start':
            spans.append((cur, float(v)))
        else:
            cur = float(v)
    spans.append((cur, total))
    return [(round(a, 3), round(b, 3)) for a, b in spans if b - a > 0.05]


def recognizer(model):
    import sherpa_onnx
    m = model or os.environ.get('ASR_MODEL')
    if not m or not os.path.isdir(m):
        sys.exit('找不到识别模型目录：用 --model 指定，或设环境变量 ASR_MODEL（见文件开头的下载说明）')
    onnx = next(os.path.join(m, f) for f in ('model.int8.onnx', 'model.onnx') if os.path.exists(os.path.join(m, f)))
    return sherpa_onnx.OfflineRecognizer.from_paraformer(paraformer=onnx, tokens=os.path.join(m, 'tokens.txt'), num_threads=2)


def load16k(path):
    import numpy as np
    raw = subprocess.run([FFMPEG, '-v', 'error', '-i', path, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def recognize(rec, x, a, b, sr=16000):
    s = rec.create_stream(); s.accept_waveform(sr, x[int(max(0, a) * sr):int(b * sr)]); rec.decode_stream(s)
    return s.result.text


def transcribe(path, model=None, noise=-40, min_silence=0.2):
    rec, x = recognizer(model), load16k(path)
    return [dict(a=a, b=b, text=recognize(rec, x, a - 0.05, b + 0.05)) for a, b in silences(path, noise, min_silence)]


def match(segs, lines):
    """segs: [{a,b,text}]，lines: [str]。返回每句的 {i, t0, t1, k0, k1, cov, text}，没找到的句子 t0=None。"""
    ac, ai = [], []
    for k, s in enumerate(segs):
        for c in CJK.findall(s['text']):
            ac.append(c); ai.append(k)
    sc, si = [], []
    for i, l in enumerate(lines):
        for c in CJK.findall(l):
            sc.append(c); si.append(i)
    s2a = {}
    for a, b, n in difflib.SequenceMatcher(None, sc, ac, autojunk=False).get_matching_blocks():
        for q in range(n):
            s2a[a + q] = b + q
    out = []
    for i, l in enumerate(lines):
        idx = [p for p in range(len(sc)) if si[p] == i]
        hit = [s2a[p] for p in idx if p in s2a]
        cov = round(len(hit) / max(1, len(idx)), 2)
        if not hit or cov < 0.3:
            out.append(dict(i=i, t0=None, t1=None, cov=cov, text=l)); continue
        k0, k1 = ai[min(hit)], ai[max(hit)]
        out.append(dict(i=i, t0=segs[k0]['a'], t1=segs[k1]['b'], k0=k0, k1=k1, cov=cov, text=l))
    return out


def report(segs, res):
    used = set()
    for r in res:
        if r['t0'] is not None:
            used |= set(range(r['k0'], r['k1'] + 1))
    notes = []
    for r in res:
        if r['t0'] is None:
            notes.append(f"漏读  第 {r['i']} 句：{r['text']}")
        elif r['cov'] < 0.85:
            notes.append(f"部分漏读（{r['cov']:.0%}） 第 {r['i']} 句 {r['t0']:.2f}s：{r['text']}")
        if r['t0'] is not None and re.match(r'[A-Za-z]', r['text']) and r['k0'] > 0 and (r['k0'] - 1) not in used:
            notes.append(f"英文开头 第 {r['i']} 句：前一段 {segs[r['k0'] - 1]['a']:.2f}s「{segs[r['k0'] - 1]['text']}」可能是它的开头")
    for k, s in enumerate(segs):
        if k not in used and CJK.search(s['text']) and not (any(r['t0'] is not None and r['k0'] - 1 == k and re.match(r'[A-Za-z]', r['text']) for r in res)):
            notes.append(f"多读  {s['a']:.2f}–{s['b']:.2f}s「{s['text']}」稿子里没有")
    prev = None
    for r in res:
        if r['t0'] is None:
            continue
        if prev is not None and r['t0'] < prev['t1']:
            notes.append(f"重叠  第 {prev['i']} 句和第 {r['i']} 句在同一段里，两句之间没停顿，用 cut 找切点")
        prev = r
    return notes


def cut_point(path, start, end, before, model=None, step=0.05):
    """在 [start, end] 里找一个时刻 t：start–t 识别出的文字以 before 结尾，t–end 不以 before 开头。返回 t。"""
    rec, x = recognizer(model), load16k(path)
    best = None; t = start + 0.3
    while t < end - 0.2:
        left = recognize(rec, x, start, t)
        if left.endswith(before):
            best = t
            right = recognize(rec, x, t, end)
            if not right.startswith(before[-1:]):
                return round(t, 2)
        elif best is not None:
            break
        t += step
    return round(best, 2) if best is not None else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    t = sub.add_parser('transcribe'); t.add_argument('audio'); t.add_argument('out'); t.add_argument('--model')
    t.add_argument('--noise', type=float, default=-40); t.add_argument('--min-silence', type=float, default=0.2)
    m = sub.add_parser('match'); m.add_argument('segments'); m.add_argument('script'); m.add_argument('out'); m.add_argument('--report', action='store_true')
    c = sub.add_parser('cut'); c.add_argument('audio'); c.add_argument('--start', type=float, required=True); c.add_argument('--end', type=float, required=True)
    c.add_argument('--before', required=True); c.add_argument('--model')
    a = ap.parse_args()
    if a.cmd == 'transcribe':
        segs = transcribe(a.audio, a.model, a.noise, a.min_silence)
        json.dump(segs, open(a.out, 'w'), ensure_ascii=False, indent=0)
        for s in segs:
            print(f"{s['a']:8.2f}  {s['text']}")
    elif a.cmd == 'match':
        segs = json.load(open(a.segments))
        lines = [l.strip() for l in open(a.script, encoding='utf-8') if l.strip()]
        res = match(segs, lines)
        json.dump(res, open(a.out, 'w'), ensure_ascii=False, indent=0)
        found = sum(r['t0'] is not None for r in res)
        print(f'{found}/{len(res)} 句在录音里找到')
        if a.report:
            for n in report(segs, res):
                print(n)
    else:
        print(cut_point(a.audio, a.start, a.end, a.before, a.model))


if __name__ == '__main__':
    main()
