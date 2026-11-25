#!/usr/bin/env python3
"""素材清单：每下载一个素材就登记来源和许可，发布前一次性检查并生成署名。

  python3 manifest.py add  项目目录 raw/marx.jpg --title "马克思肖像" --author "J.J.E. Mayall" --year 1875 \\
        --license PD --source https://commons.wikimedia.org/wiki/File:... [--via 镜像地址] [--note 备注]
  python3 manifest.py check   项目目录      # 有不能用或待核实的素材时退出码为 1
  python3 manifest.py credits 项目目录      # 输出可贴进网页和视频简介的署名清单

许可写法：PD（公有领域）、CC0、CC-BY-4.0、CC-BY-SA-4.0、CC-BY-NC-4.0、OFL、own（自己做的）、
permission（已拿到书面授权，--note 写明授权范围）、unknown（还没查清）。
"""
import argparse, hashlib, json, os, sys

FILE = 'assets.json'
OK = ('PD', 'CC0', 'OFL', 'OWN', 'PERMISSION')


def verdict(lic):
    """返回 (能否用于公开发布, 说明)。"""
    u = lic.upper().replace('_', '-').replace(' ', '-')
    if u in OK:
        return True, ''
    if u.startswith('CC-BY'):
        if '-NC' in u:
            return False, '禁止商用（NC），带收益的平台不要用'
        if '-ND' in u:
            return False, '禁止演绎（ND），不能裁剪、调色或做成点云'
        if '-SA' in u:
            return False, '相同方式共享（SA），整个作品要按同一许可发布；确认接受再手动改为 permission'
        return True, '须署名'
    return False, '许可未知，查清前不发布'


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def load(root):
    p = os.path.join(root, FILE)
    if not os.path.exists(p):
        return []
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def save(root, items):
    with open(os.path.join(root, FILE), 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def add(root, path, **meta):
    full = os.path.join(root, path)
    entry = {'file': path, 'sha256': digest(full), 'bytes': os.path.getsize(full)}
    try:
        from PIL import Image
        with Image.open(full) as im:
            entry['size'] = list(im.size)
    except Exception:
        pass
    entry.update({k: v for k, v in meta.items() if v})
    items = [e for e in load(root) if e['file'] != path] + [entry]
    save(root, items)
    return entry


def check(root):
    problems = []
    for e in load(root):
        ok, why = verdict(e.get('license', 'unknown'))
        full = os.path.join(root, e['file'])
        if not os.path.exists(full):
            problems.append(f"{e['file']}：文件不见了")
        elif digest(full) != e['sha256']:
            problems.append(f"{e['file']}：文件和登记时不一样，重新登记或换回原件")
        if not ok:
            problems.append(f"{e['file']}：{why}")
        if not e.get('source'):
            problems.append(f"{e['file']}：没有来源页面")
        if e.get('via') and not e.get('verified'):
            problems.append(f"{e['file']}：从镜像下载，尚未和原始来源核对（核对后加 --verified）")
    return problems


def credits(root):
    lines = []
    for e in load(root):
        ok, why = verdict(e.get('license', 'unknown'))
        who = '，'.join(str(x) for x in (e.get('author'), e.get('year')) if x)
        lic = {'PD': '公有领域', 'OWN': '自制'}.get(e.get('license', '').upper(), e.get('license', '未知'))
        lines.append(f"- {e.get('title', e['file'])}" + (f"：{who}" if who else '') + f"，{lic}。" + ('' if ok else f"（{why}）"))
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('add'); a.add_argument('root'); a.add_argument('path')
    for k in ('title', 'author', 'year', 'license', 'source', 'via', 'note'):
        a.add_argument('--' + k, default='')
    a.add_argument('--verified', action='store_true')
    for name in ('check', 'credits'):
        sub.add_parser(name).add_argument('root')
    args = ap.parse_args()
    if args.cmd == 'add':
        meta = {k: getattr(args, k) for k in ('title', 'author', 'year', 'license', 'source', 'via', 'note', 'verified')}
        print(json.dumps(add(args.root, args.path, **meta), ensure_ascii=False))
    elif args.cmd == 'check':
        problems = check(args.root)
        print('\n'.join(problems) or f'{len(load(args.root))} 个素材都可以发布')
        sys.exit(1 if problems else 0)
    else:
        print(credits(args.root))


if __name__ == '__main__':
    main()
