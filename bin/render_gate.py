# -*- coding: utf-8 -*-
"""本机渲染闸门（2026-12-01 子任务并行）：几件后台 AI 活同时跑时，CPU 重的本地渲染（动画出片、口播画面、导航条、HyperFrames、Blender、字幕整轨）
同一时间最多 N 个，多的排队，不让渲染互相拖慢。N 默认 逻辑核数/4（18 核 → 4；一个渲染本身就用满好几个核：Chrome／ffmpeg 多线程），
设置里“渲染并发”可改，后台 AI 的环境变量 THINKCUT_RENDER_SLOTS 带过来。

做法：~/.cache/ai-talking-head-edit/render-slots/ 下 N 个锁文件（fcntl，进程退出系统自动放锁），拿到哪个算哪个；拿到后设 THINKCUT_RENDER_SLOT，
它起的子进程（几路 Chrome、ffmpeg）不再另拿（一个命令内部的并行照旧）。拿不到就等，等的时候写 THINKCUT_RENDER_WAIT_FILE（子任务卡片显示“等渲染”）。
只在后台 AI 里生效（程序看到 THINKCUT_RENDER_GATE 才走闸门，engine.Adapter.env 设）；人在终端里跑不排队。

用法：程序里 with slot('导航条 render'): …；命令行 python3 render_gate.py run -- 命令 参数…（AI 自己跑长的 ffmpeg 时套一层）。
测试：THINKCUT_RENDER_DIR 换文件夹。
"""
import contextlib
import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def default_slots():
    return max(1, (os.cpu_count() or 4) // 4)


def slots():
    try: n = int(os.environ.get('THINKCUT_RENDER_SLOTS') or 0)
    except ValueError: n = 0
    return n if n > 0 else default_slots()


def folder():
    return Path(os.environ.get('THINKCUT_RENDER_DIR') or Path.home() / '.cache' / 'ai-talking-head-edit' / 'render-slots')


def _try(n, what):
    d = folder(); d.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        f = open(d / f'slot-{i}.lock', 'a+', encoding='utf-8')
        try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            f.close(); continue
        f.seek(0); f.truncate(); f.write(json.dumps({'谁': what, '进程': os.getpid(), '开始': time.strftime('%F %T')}, ensure_ascii=False)); f.flush()
        return i, f
    return None, None


def busy():
    """现在有几个渲染在跑（只读，给页面和测试看）。"""
    d = folder(); n = 0
    for p in d.glob('slot-*.lock') if d.is_dir() else []:
        with open(p, 'a+') as f:
            try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: n += 1; continue
            fcntl.flock(f, fcntl.LOCK_UN)
    return n


@contextlib.contextmanager
def slot(what='渲染', wait=None):
    """拿一个渲染名额，用完放回。已经在名额里（父进程拿过）就直接做。wait：最多等几秒（默认一直等）。"""
    if os.environ.get('THINKCUT_RENDER_SLOT'):
        yield None; return
    n = slots(); t0 = time.time(); told = False; mark = os.environ.get('THINKCUT_RENDER_WAIT_FILE')
    i, f = _try(n, what)
    while f is None:
        if not told:
            print(f'本机同时在渲染的已经有 {n} 个（渲染并发上限），排队等前面的做完…', file=sys.stderr, flush=True); told = True
            if mark:
                with contextlib.suppress(OSError): Path(mark).write_text(json.dumps({'等': '渲染', '什么': what, '进程': os.getpid(), '开始': time.strftime('%F %T')}, ensure_ascii=False), encoding='utf-8')
        if wait is not None and time.time() - t0 > wait: raise TimeoutError(f'等渲染名额超过 {wait} 秒')
        time.sleep(0.5); i, f = _try(n, what)
    if told and mark:
        with contextlib.suppress(OSError): Path(mark).unlink()
    os.environ['THINKCUT_RENDER_SLOT'] = str(i)
    try: yield i
    finally:
        os.environ.pop('THINKCUT_RENDER_SLOT', None)
        with contextlib.suppress(Exception): fcntl.flock(f, fcntl.LOCK_UN)
        f.close()


def gated(what):
    """程序入口用：后台 AI 里（THINKCUT_RENDER_GATE 设了）走闸门，别处什么也不做。"""
    if not os.environ.get('THINKCUT_RENDER_GATE'): return contextlib.nullcontext()
    return slot(what)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ['busy']: print(busy()); return 0
    if a[:1] != ['run'] or '--' not in a: sys.exit('用法：render_gate.py run -- 命令 参数…（拿一个渲染名额再跑）；render_gate.py busy（几个在跑）')
    cmd = a[a.index('--') + 1:]
    if not cmd: sys.exit('-- 后面要写命令')
    with slot(' '.join(cmd)[:120]):
        return subprocess.call(cmd)


if __name__ == '__main__':
    sys.exit(main())
