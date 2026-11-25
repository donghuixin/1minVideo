#!/usr/bin/env python3
"""把时间线网页逐帧录成视频、动图或检查用拼图。

页面需要提供两个全局量（template/player.js 已提供）：
  window.READY === true        素材和字体都载入后置位
  window.frameAt(秒, 质量)      画出该时刻并返回 JPEG 的 data URL
因为每一帧都是按时间算出来的，录制不依赖实时播放，慢机器上也不会掉帧。

  python3 record.py video 网页目录 out.mp4 [--page index.html] [--start 0 --end 60] [--fps 30] [--audio mix.wav]
  python3 record.py gif   网页目录 out.gif --start 12 --end 18 [--width 480 --fps 12]
  python3 record.py sheet 网页目录 out.jpg --times 0.5,9.1,13.9,59.5   # 抽帧拼图：开场、转场、结尾
依赖：playwright（python -m playwright install chromium）、ffmpeg；sheet 另需 Pillow。
"""
import argparse, base64, functools, http.server, io, os, subprocess, sys, threading, time

FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=root)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def session(root, page, fn, size=(1920, 1080), js=None):
    from playwright.sync_api import sync_playwright
    srv = serve(os.path.abspath(root))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            pg = browser.new_page(viewport={'width': size[0], 'height': size[1]})
            errors = []
            pg.on('pageerror', lambda e: errors.append(str(e)))
            pg.goto(f'http://127.0.0.1:{srv.server_address[1]}/{page}?record=1')
            pg.wait_for_function('window.READY === true', timeout=90000)
            if js:
                pg.evaluate(js)
            result = fn(pg)
            browser.close()
            if errors:
                print('页面报错：', errors[:5], file=sys.stderr)
            return result
    finally:
        srv.shutdown()


def frame(pg, t, q=0.94):
    return base64.b64decode(pg.evaluate(f'frameAt({t:.5f}, {q})').split(',', 1)[1])


def duration(pg):
    return float(pg.evaluate('window.FILM_DURATION || 0'))


def pipe_frames(pg, start, end, fps, proc):
    n = int(round((end - start) * fps)); began = time.time()
    for i in range(n):
        proc.stdin.write(frame(pg, start + i / fps))
        if i % 150 == 0:
            print(f'{i}/{n} 帧  {time.time() - began:.0f}s', flush=True)
    proc.stdin.close(); proc.wait()
    if proc.returncode:
        raise SystemExit('ffmpeg 失败')


def cmd_video(a):
    def run(pg):
        end = a.end if a.end else duration(pg)
        cmd = [FFMPEG, '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', str(a.fps), '-c:v', 'mjpeg', '-i', '-']
        if a.audio:
            cmd += ['-i', a.audio, '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '192k', '-shortest']
        cmd += ['-c:v', 'libx264', '-preset', 'medium', '-crf', str(a.crf), '-pix_fmt', 'yuv420p', '-movflags', '+faststart', a.out]
        pipe_frames(pg, a.start, end, a.fps, subprocess.Popen(cmd, stdin=subprocess.PIPE))
    session(a.root, a.page, run, js=a.js)


def cmd_gif(a):
    def run(pg):
        end = a.end if a.end else duration(pg)
        vf = (f'scale={a.width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors={a.colors}:stats_mode=diff[p];'
              f'[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle')
        cmd = [FFMPEG, '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', str(a.fps), '-c:v', 'mjpeg', '-i', '-', '-vf', vf, a.out]
        pipe_frames(pg, a.start, end, a.fps, subprocess.Popen(cmd, stdin=subprocess.PIPE))
    # 动图默认关掉胶片颗粒：逐帧变化的噪点会让 GIF 体积涨好几倍
    session(a.root, a.page, run, js=a.js or 'window.FX_GRAIN = 0')


def cmd_sheet(a):
    from PIL import Image
    times = [float(x) for x in a.times.split(',')]
    images = session(a.root, a.page, lambda pg: [Image.open(io.BytesIO(frame(pg, t, 0.85))) for t in times], js=a.js)
    w, h = a.width, a.width * 9 // 16
    rows = (len(images) + a.cols - 1) // a.cols
    sheet = Image.new('RGB', (a.cols * w, rows * h))
    for i, im in enumerate(images):
        sheet.paste(im.resize((w, h)), ((i % a.cols) * w, (i // a.cols) * h))
    sheet.save(a.out, quality=88)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name, fn in (('video', cmd_video), ('gif', cmd_gif), ('sheet', cmd_sheet)):
        s = sub.add_parser(name); s.set_defaults(fn=fn)
        s.add_argument('root'); s.add_argument('out'); s.add_argument('--page', default='index.html')
        s.add_argument('--js', help='录制前在页面里执行的一段脚本')
        if name != 'sheet':
            s.add_argument('--start', type=float, default=0); s.add_argument('--end', type=float, default=0)
    sub.choices['video'].add_argument('--fps', type=int, default=30); sub.choices['video'].add_argument('--crf', type=int, default=18)
    sub.choices['video'].add_argument('--audio')
    sub.choices['gif'].add_argument('--fps', type=int, default=12); sub.choices['gif'].add_argument('--width', type=int, default=480)
    sub.choices['gif'].add_argument('--colors', type=int, default=128)
    sub.choices['sheet'].add_argument('--times', required=True); sub.choices['sheet'].add_argument('--cols', type=int, default=4)
    sub.choices['sheet'].add_argument('--width', type=int, default=480)
    a = ap.parse_args(); a.fn(a)


if __name__ == '__main__':
    main()
