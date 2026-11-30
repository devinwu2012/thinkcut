#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""连真达芬奇的检查（2026-11-29 QA走查）：只在这台 Mac 上手动跑，不进 bin/test_all.py，也不进 GitHub 自动测试。

  python3 bin/check_real.py <试验项目文件夹>                 # 项目要有审核线（做到初剪以后）
  python3 bin/check_real.py <试验项目文件夹> --play 60       # 播放检查放多少秒（默认 10；发大版本前用 60）
  python3 bin/check_real.py <试验项目文件夹> --shots 文件夹   # 顺便截图

查什么（都在真页面上点，后面是真达芬奇）：
  1. 达芬奇开着别的时间线时，审片栏拦住播放、出“切到审核线”；点了以后达芬奇真的切到审核线（切之前先保存）。
  2. 点全文里的字、点时间条：达芬奇播放头跳到的位置和页面一致。
  3. 播放：页面按空格，达芬奇真的在放；放 N 秒后暂停，达芬奇走过的时间、页面高亮走到的位置都对得上。
  4. 播放期间程序坞里没有 Python 图标（按空格小服务是“附属程序”）。
  5. “这一帧有问题”截得出达芬奇当前画面（截完把这条标记删掉）。
规矩：
  - 只认试验项目：项目文件夹不在开发用的“试验项目”文件夹里就不跑（真片子不拿来试）。
  - 达芬奇只有一个：开着别的工程时要加 --switch 才会动它——先保存当前工程，检查完切回原来的库、工程、时间线和播放头。正在渲染不跑。
  - 第 3、4 项要人在：屏幕锁着、或没给系统的 Python“辅助功能”权限时空格发不过去，这两项记“没验”，其余照查。
"""
import contextlib, io, json, os, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'studio' / 'skill' / 'thinkcut-edit' / 'scripts')); sys.path.insert(0, str(ROOT / 'bin'))
os.environ['THINKCUT_NO_OPEN'] = '1'; os.environ.setdefault('PYTHONUTF8', '1')
import test_e2e_ui as E2E          # noqa: E402  （只用它的 drive、node、VIS）

RESULTS = []


def note(state, msg, more=''):
    RESULTS.append((state, msg)); print(f'{state} {msg}' + (f'：{more}' if more else ''), flush=True)


def check(ok, msg, more=''): note('通过' if ok else '失败', msg, '' if ok else more)


def trial_root():
    import thinkcut_config
    with contextlib.suppress(Exception): return Path(thinkcut_config.load().path('试验田')).resolve()
    return (ROOT.parent / '试验项目').resolve()


def locked():
    """屏幕是不是锁着（最前面的程序是登录窗口）。"""
    r = subprocess.run('lsappinfo info -only name $(lsappinfo front)', shell=True, capture_output=True, text=True)
    return 'loginwindow' in r.stdout


def dock_pythons():
    """程序坞里占着图标的 Python 进程（系统把它当成带界面的程序）：[(pid, 命令)]。"""
    out = []
    txt = subprocess.run(['lsappinfo', 'list'], capture_output=True, text=True).stdout
    for blk in txt.split('\n\n'):
        if 'com.apple.python' not in blk and '"Python"' not in blk: continue
        if 'type="Foreground"' not in blk: continue
        pid = next((x.split('=')[1].strip().split()[0] for x in blk.split('\n') if x.strip().startswith('pid =') or ' pid = ' in x), '')
        cmd = subprocess.run(['ps', '-p', pid, '-o', 'command='], capture_output=True, text=True).stdout.strip() if pid.isdigit() else ''
        if 'ThinkCut' in cmd or str(ROOT) in cmd or 'thinkcut' in cmd or '按空格' in cmd: out.append((pid, cmd[-120:]))
    return out


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if not args: print(__doc__); return 2
    opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d          # noqa: E731
    play_s = float(opt('--play', 10)); shots = Path(opt('--shots')).resolve() if '--shots' in argv else None
    from thinkcut import workbench as W, resolve
    from thinkcut.common import rj
    pd = Path(args[0]).resolve(); troot = trial_root()
    if troot not in pd.parents: print(f'停止：只在试验项目上跑（{troot} 里的）。{pd} 不是试验项目，真片子不拿来试。'); return 2
    if not E2E.node(): print('停止：没装 node，点不了页面'); return 2
    job = W.open_film(pd)
    if W.lite(job) or not job.get('review_timeline'): print('停止：这个项目还没有审核线（job.json 里没有 review_timeline）：先做到初剪完成'); return 2
    review, main_tl, fps = job['review_timeline'], job.get('main_timeline'), float(job.fps)

    r = resolve.connect(); pm = r.GetProjectManager(); cur = pm.GetCurrentProject()
    if cur and cur.IsRenderingInProgress(): print('停止：达芬奇正在渲染，这次不动它'); return 2
    back = resolve._where(pm, cur); tc0 = cur.GetCurrentTimeline().GetCurrentTimecode() if cur and cur.GetCurrentTimeline() else None
    other = bool(cur) and cur.GetName() not in (job['project'], 'Untitled Project')
    if other and '--switch' not in argv:
        print(f"停止：达芬奇开着别的工程「{cur.GetName()}」。确认现在没人在用它，再加 --switch 跑：会先保存它，检查完切回去。"); return 2
    print(f"达芬奇原来开着：{(back or {}).get('project')} ／ {(back or {}).get('timeline')} ／ {tc0}")

    def tl_now():
        p = pm.GetCurrentProject(); t = p and p.GetCurrentTimeline()
        return (p.GetName() if p else None), (t.GetName() if t else None), t

    def head(t):
        """播放头在这条线的第几秒。"""
        return (W.DV._frames(t.GetCurrentTimecode(), fps) - W.DV._frames(t.GetStartTimecode(), fps)) / fps

    port = None; reused = True
    try:
        with contextlib.redirect_stdout(io.StringIO()): url, reused = W.start(job)
        base = str(url).rstrip('/'); port = int(base.rsplit(':', 1)[1])
        VIS = E2E.VIS

        def run(title, steps):
            rows, code, err = E2E.drive(steps, shots)
            if code == 3: note('没验', title, err or '无头 Chrome 起不来'); return False
            for x in rows: check(x['ok'], f"{title}｜{x['name']}", x.get('error', ''))
            return all(x['ok'] for x in rows) and len(rows) == len(steps)

        # —— 1. 开着别的线：拦住、切到审核线 ——
        pname, tname, t = tl_now()
        if pname == job['project'] and main_tl and tname != main_tl:          # 同一个工程：先切到口播主线，造出“时间线不对”
            p = pm.GetCurrentProject(); m = resolve.timelines(p).get(main_tl)
            if m: pm.SaveProject(); p.SetCurrentTimeline(m)
        pname, tname, t = tl_now(); wrong = not (pname == job['project'] and tname == review)
        steps = [{'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'}]
        if wrong:
            steps += [{'name': '达芬奇开着的不是审核线：出提示条和“切到审核线”', 'do': 'wait', 'expr': f"{VIS}(document.querySelector('#rvbar [data-rv=switch]'))", 'ms': 15000},
                      {'name': '这时点播放', 'do': 'click', 'sel': '#play'},
                      {'name': '不播，页面说原因', 'do': 'wait', 'expr': "document.getElementById('toast').textContent.includes('达芬奇没播')"},
                      {'name': '截图', 'do': 'shot', 'file': '真达芬奇_开错提示.jpg'},
                      {'name': '点“切到审核线”', 'do': 'click', 'sel': '#rvbar [data-rv=switch]'}]
        steps += [{'name': '提示条收起，栏名旁写达芬奇正放审核线', 'do': 'wait', 'expr': f"document.getElementById('rvbar').hidden&&{VIS}(document.getElementById('dvline'))&&document.getElementById('dvline').textContent.includes({json.dumps(review, ensure_ascii=False)})", 'ms': 120000}]
        run('切到审核线', steps)
        pname, tname, t = tl_now()
        check((pname, tname) == (job['project'], review), '切到审核线｜达芬奇里当前真的是这个项目的审核线', f'现在是 {pname} ／ {tname}')
        if (pname, tname) != (job['project'], review): return finish(1)
        dur = (t.GetEndFrame() - t.GetStartFrame()) / fps

        # —— 2. 点字、点时间条：位置一致 ——
        run('跳转', [{'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'},
                   {'name': '等达芬奇接上', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('dvline'))", 'ms': 15000},
                   {'name': '点时间条正中间', 'do': 'click', 'sel': '.tl', 'after': 1500},
                   {'name': '页面时钟跟着变', 'do': 'wait', 'expr': "document.getElementById('clock').textContent.trim().length>0"}])
        got = head(t); check(abs(got - dur / 2) < 1.5, f'跳转｜点时间条正中间，达芬奇播放头到了一半的位置（{dur / 2:.1f} 秒）', f'达芬奇在 {got:.2f} 秒')
        OPEN = [{'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'}, {'name': '等达芬奇接上', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('dvline'))", 'ms': 15000}]          # 每一段是一个新开的浏览器：先打开页面
        run('跳转', OPEN + [{'name': '点全文里第一段字', 'do': 'click', 'sel': '.say-text', 'after': 1500}])
        got2 = head(t); pg = json.loads(urllib.request.urlopen(base + '/api/dv', timeout=5).read())
        check(pg.get('ok') and abs(pg['t'] - got2) < 0.1 and abs(got2 - got) > 0.5, '跳转｜点字以后达芬奇跳走了，页面读到的位置和达芬奇一致', f'达芬奇 {got2:.2f} 秒，页面 {pg.get("t")}，之前 {got:.2f}')

        # —— 5. 这一帧有问题 ——
        before = {m['id'] for m in W.load(job)['markers']}
        run('截帧', OPEN + [{'name': '点“这一帧有问题”', 'do': 'click', 'sel': '#flag', 'after': 6000}])
        new = [m for m in W.load(job)['markers'] if m['id'] not in before]
        img = bool(new) and bool(new[0].get('frame') or new[0].get('imgs'))
        check(bool(new) and img, '截帧｜记下一条标记，带达芬奇当前这一帧的截图', f'新标记 {new}')
        for m in new:          # 清掉这条试验标记（走页面接口：只有页面能删）
            with contextlib.suppress(Exception):
                q = urllib.request.Request(base + '/api/delete', json.dumps({'id': m['id']}).encode(), {'Content-Type': 'application/json', 'Origin': base, 'Sec-Fetch-Site': 'same-origin', 'Cookie': W.cookie_header(base)})
                urllib.request.urlopen(q, timeout=10)

        # —— 3、4. 播放和程序坞 ——
        if locked():
            note('没验', f'播放｜屏幕锁着，空格发不到达芬奇：播放 {play_s:.0f} 秒的位置对齐、程序坞图标没验（解锁后人在的时候再跑）')
        else:
            t.SetCurrentTimecode(resolve.tcode(W.DV._frames(t.GetStartTimecode(), fps) + round(2 * fps), fps)); time.sleep(0.5); a = head(t)
            ok = run('播放', [{'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'},
                            {'name': '等达芬奇接上', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('dvline'))", 'ms': 15000},
                            {'name': '按空格（开始播放）', 'do': 'key', 'key': ' ', 'code': 'Space', 'after': 2500},
                            {'name': '页面写“达芬奇在播放”（没说没权限、没播）', 'do': 'wait', 'expr': "document.getElementById('dvword').textContent.includes('播放')&&!document.getElementById('toast').textContent.includes('没播')", 'ms': 8000}])
            if not ok:
                note('没验', '播放｜空格没让达芬奇放起来（多半是没给系统的 Python“辅助功能”权限，页面上有怎么给）：位置对齐、程序坞图标没验')
            else:
                t0 = time.time(); icons = set()
                while time.time() - t0 < play_s: icons.update(dock_pythons()); time.sleep(1.0)
                pg = json.loads(urllib.request.urlopen(base + '/api/dv', timeout=5).read()); played = pg.get('played')
                run('播放', [{'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'},
                           {'name': '页面知道达芬奇在播放（页面准备好了再按键）', 'do': 'wait', 'expr': "document.getElementById('dvword').textContent.includes('播放')", 'ms': 15000},
                           {'name': '按空格（暂停）', 'do': 'key', 'key': ' ', 'code': 'Space', 'after': 2500},
                           {'name': '暂停后页面重新读到位置', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('dvline'))", 'ms': 15000}])
                b = head(t); went = b - a
                check(abs(went - (play_s + 2.5)) < 4, f'播放｜放了约 {play_s + 2.5:.0f} 秒，达芬奇播放头走了差不多这么多', f'走了 {went:.1f} 秒（{a:.1f} → {b:.1f}）')
                check(played is not None and abs((a + played) - b) < 3.5, '播放｜播放时页面往前推的位置和达芬奇停下时的位置对得上（差 3.5 秒内，含暂停那一下）', f'页面推到 {a + (played or 0):.1f}，达芬奇停在 {b:.1f}')
                check(not icons, f'播放｜播放 {play_s:.0f} 秒期间程序坞里没有 Python 图标', f'占着图标的：{sorted(icons)}')
        return finish(0)
    finally:
        with contextlib.suppress(Exception), contextlib.redirect_stdout(io.StringIO()):
            if port and not reused: W.stop(job)          # 这次检查自己起的审片台才停；本来就开着的（用户、AI 正在用）不动
        # 切回原来的：库、工程、时间线、播放头
        with contextlib.suppress(Exception):
            p = pm.GetCurrentProject()
            if p and p.GetName() == job['project']: pm.SaveProject()
            if back and back.get('project') and back['project'] != 'Untitled Project' and (other or back['project'] == job['project']):
                msg = resolve._go_back(pm, back); p = pm.GetCurrentProject(); tl = p and p.GetCurrentTimeline()
                if tl and tc0: tl.SetCurrentTimecode(tc0)
                print(msg.lstrip('。') or '达芬奇留在原来的工程')


def finish(code):
    bad = [m for s, m in RESULTS if s == '失败']; skip = [m for s, m in RESULTS if s == '没验']
    print(f"\n连真达芬奇的检查：{len([1 for s, _ in RESULTS if s == '通过'])} 项通过，{len(bad)} 项没过，{len(skip)} 项没验")
    for m in skip: print('  没验：' + m)
    return 1 if bad or code else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
