#!/usr/bin/env python3
"""把 template/cover.html 按配置截成封面 PNG，也能把封面接到成片开头。

  python3 cover.py 目录 封面.png [--cfg cover.json] [--size 1920x1080]
目录里要有 cover.html（从 template/ 复制）和配置文件；角色图、手里举的作品图用相对路径写在配置里。
配置字段见 template/cover.json：title 两行、subtitle（可含 <b> 强调）、chips 顶部小胶囊、badges 底部勾选标签、
stamp 角章、glows 背景光晕、characters 角色（img 角色图，hold 手里举的图，位置、角度、名牌颜色）。
竖屏另写一份配置（width 1080、height 1920，重新摆位置），不要裁横屏。
把封面停在片头：python3 post.py prepend 成片.mp4 封面.png 输出.mp4 --hold 3
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from record import serve


def shoot(root, out, cfg='cover.json', size=(1920, 1080)):
    from playwright.sync_api import sync_playwright
    srv = serve(os.path.abspath(root))
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={'width': size[0], 'height': size[1]})
            pg.goto(f'http://127.0.0.1:{srv.server_address[1]}/cover.html?cfg={cfg}')
            pg.wait_for_function('window.READY === true', timeout=30000); pg.screenshot(path=out); b.close()
    finally:
        srv.shutdown()


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root'); ap.add_argument('out'); ap.add_argument('--cfg', default='cover.json'); ap.add_argument('--size', default='1920x1080')
    a = ap.parse_args()
    shoot(a.root, a.out, a.cfg, tuple(int(x) for x in a.size.split('x'))); print(a.out)
