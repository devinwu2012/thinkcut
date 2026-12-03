#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审片台代办（2026-11-26 架构审查定：后台 AI 不拿钥匙原文；Codex 命令关网，连本机回环也不通）。

2026-11-30 起后台 AI 不再用代办（用户：“把他的权限跟你一样高就可以了”）：engine.py 不再给 AI 设 THINKCUT_BROKER_DIR，
程序入口的 hook() 就照常在 AI 那边直接跑，只按 THINKCUT_AI_SCOPE 拦对话里不该跑的（enforce：项目对话不导出、不上传；首页对话只跑开项存档这几个）。
下面代办的那一套（单子、服务这边照单跑、Blender 专用沙盒）留着，没人再往代办文件夹放单子；要退回去只要 engine.py 再设 THINKCUT_BROKER_DIR。

后台 AI（审片台起的 Claude Code／Codex，环境里有 THINKCUT_AI_BACKGROUND）跑下面这些我们自己的程序时，程序入口不在 AI 那边跑，
而是把“跑哪个程序、什么参数、在哪个文件夹”写成一张单子放进代办文件夹（THINKCUT_BROKER_DIR），
审片台服务（不在 AI 的沙盒里：能读钥匙串、能连本机达芬奇、能联网）照单跑，把输出和退出码写回来，AI 只拿到结果。
走文件不走网络。

- 只代办白名单里的程序（SCRIPTS）：豆包识别／合成、蚁小二（yxer_secure 自己拒 publish）、所有要连达芬奇的入口、生图入口。
  程序路径由服务自己定，AI 给的只是名字。项目里复制的 出片.py 只有和程序里的模板一字不差才代跑（AI 改过的不代跑）。
- 工作目录和参数里的路径必须在项目文件夹（和临时目录）里。
- 环境用服务自己的，AI 那边的环境变量一个都不带过去（不能借环境变量换程序、换生图命令）。
- 整片导出、上传的闸（export_gate／final_gate）在程序里，代办照样过闸：只认用户在审片台页面上点的定稿。
- 输出里如果出现钥匙原文，换成 [已隐藏]。
- 每张单子一个线程（`edit_project.py serve` 这种常驻的不会堵住后面的）；用户点“停止”时 stop_all 结束代办起的进程。
"""
import contextlib
import hashlib
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

ENV_DIR = 'THINKCUT_BROKER_DIR'
BACKGROUND = 'THINKCUT_AI_BACKGROUND'
PROGRAM = Path(__file__).resolve().parents[1]
EDIT = 'studio/skill/thinkcut-edit/scripts/thinkcut_edit.py'
COVER = 'cover/skill/thinkcut-cover/scripts/thinkcut_cover.py'
SCRIPTS = {
    # 钥匙：豆包识别、合成，蚁小二存草稿
    'doubao_tts.py': 'core/bin/doubao_tts.py', 'doubao_direct_asr.py': 'core/bin/doubao_direct_asr.py',
    'transcribe_video.py': 'core/bin/transcribe_video.py', 'yxer_secure.py': 'projects/bin/yxer_secure.py',
    # 达芬奇（本机脚本接口）：剪口播放进达芬奇、B-roll、花字音效、审核线／字幕／导航／导出等、存档
    'edit_project.py': 'core/bin/edit_project.py', 'broll.py': 'core/bin/broll.py', 'fx.py': 'core/bin/fx.py',
    'thinkcut_edit.py': EDIT, 'project.py': 'projects/bin/project.py',
    # 生图（命令里起 codex exec）
    'thinkcut_cover.py': COVER,
    # 挪进回收站（2026-11-27 对话框：不永久删，回收站在项目文件夹以外，AI 自己写不了）
    'thinkcut_trash.py': 'bin/thinkcut_trash.py',
    # 2026-11-28 对照“本地对话能做的后台也要能做”：写程序文件夹或用户配置档的、沙盒里跑不了的（只读的照常在 AI 那边跑，见 LOCAL_SUBS）
    'library.py': 'core/bin/library.py',                 # 素材库索引（程序文件夹 素材库/索引）
    'navigation.py': 'chapters/scripts/navigation.py',   # 导航条出片（Codex 沙盒里 swift 跑不了）、存样式预设（chapters/配置）
    'thinkcut_config.py': 'bin/thinkcut_config.py',      # 新建、删除、迁移 IP 配置档（用户配置档在项目以外）
    'thinkcut_feedback.py': 'bin/thinkcut_feedback.py',  # 交反馈单（internal/经验/待审）
}
# 这几个程序里只读、只写项目的子命令留在 AI 那边跑（不用等代办）：程序名 → (要代办的子命令, 全局选项里带值的)
CODA = {'library.py': ({'build', 'add-project', 'describe', 'notes-template', 'notes', 'refresh', 'suggest'}, {'--index', '--root'}),      # refresh/suggest 会补索引（2026-12-03）
        'navigation.py': ({'render', 'preset-save'}, set()),
        'thinkcut_config.py': ({'new', 'remove', 'migrate'}, set())}
TEMPLATES = {'出片.py': ('studio/skill/thinkcut-edit/assets/hyperframes_template', 'studio/skill/thinkcut-edit/assets/blender_template')}
WAIT_TAKEN = float(os.environ.get('THINKCUT_BROKER_TAKE') or 30)      # 这么久审片台还没接单：多半审片台没在跑
LIMIT = 8 * 3600
_WB_LOCAL = ('--reply', '--rewrite', '--publish', '--withdraw', '--list', '--round', '--stop', '--wait', '--add-material')      # --add-material：放素材只写项目文件夹（2026-11-27）


def background(environ=None):
    return bool((os.environ if environ is None else environ).get(BACKGROUND))


def active():
    return background() and bool(os.environ.get(ENV_DIR))


def _sub(argv, valued=()):
    skip = False
    for a in argv:
        if skip: skip = False; continue
        if a in valued: skip = True; continue
        if not a.startswith('-'): return a
    return ''


def local_ok(name, argv):
    """不用代办、就在 AI 那边跑的：审片台 workbench 的回写、发布、读清单（只读写项目里的文件）；CODA 里那几个程序要代办的子命令以外的。"""
    if name in CODA:
        subs, valued = CODA[name]
        return _sub(argv, valued) not in subs
    return name == 'thinkcut_edit.py' and argv[:1] == ['workbench'] and any(a in argv for a in _WB_LOCAL)


def hook(script):
    """程序入口第一句：设了代办文件夹就交给审片台代办并退出（2026-11-30 起不再设）；后台 AI 的对话里不该跑的（enforce）停下；其余照常往下跑。"""
    argv = sys.argv[1:]
    if active() and not local_ok(Path(script).resolve().name, argv): sys.exit(forward(script, argv))
    msg = enforce(script, argv)
    if msg: print('停止：' + msg, file=sys.stderr); sys.exit(2)


SCOPE = 'THINKCUT_AI_SCOPE'


def enforce(script, argv, environ=None):
    """后台 AI 在对话侧栏里跑我们的程序时，按是哪种对话拦（2026-11-30，代替以前代办文件夹各自的 policy）：
    项目对话（chat）不导出整片、不上传；首页对话（home）只跑开项存档这几个。提交 AI（submit）和不是后台 AI 的不拦（导出、上传的闸在程序里）。
    返回拦下的原因，空串＝照常跑。"""
    env = os.environ if environ is None else environ
    if not background(env): return ''
    pol = {'chat': chat_policy, 'task': task_policy, 'home': home_policy}.get(env.get(SCOPE) or '')
    if not pol: return ''
    try: pol({'script': Path(script).resolve().name, 'argv': [str(a) for a in argv]})
    except ValueError as e: return str(e)
    return ''


def _write(f, data):
    tmp = f.with_name(f.name + '.tmp'); tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8'); os.replace(tmp, f)


# ---------- AI 这边 ----------
def forward(script, argv, out=sys.stdout, err=sys.stderr):
    """把这次运行交给审片台代办，等结果；返回退出码。"""
    name = Path(script).resolve().name      # 旧名入口是软链接：按它指向的程序名认（名单里只列新名）
    if name not in SCRIPTS and name not in TEMPLATES: print(f'停止：{name} 不在审片台代办的名单里', file=err); return 2
    q = Path(os.environ[ENV_DIR]); q.mkdir(parents=True, exist_ok=True); rid = uuid.uuid4().hex[:12]
    _write(q / f'req-{rid}.json', {'id': rid, 'script': name, 'path': str(Path(script).resolve()), 'argv': [str(a) for a in argv], 'cwd': os.getcwd(), 'at': time.time()})
    print(f'（后台 AI 不直接跑 {name}：交给审片台代办（钥匙、达芬奇、联网都在那边），等结果…）', file=err, flush=True)
    t0 = time.time(); res = q / f'res-{rid}.json'; taken = q / f'run-{rid}.json'; said = 0
    while not res.exists():
        time.sleep(0.3)
        if not taken.exists() and time.time() - t0 > WAIT_TAKEN:
            with contextlib.suppress(OSError): (q / f'req-{rid}.json').unlink()
            print('停止：审片台没有接这张代办单（审片台服务可能没在跑）。请用户打开这个项目的审片台后再提交。', file=err); return 75
        if time.time() - t0 > LIMIT: print('停止：审片台代办超过 8 小时没结束', file=err); return 124
        if taken.exists() and time.time() - said > 60:
            said = time.time(); print(f'（审片台代办在跑 {name}，已 {int(time.time() - t0)} 秒）', file=err, flush=True)
    try: r = json.loads(res.read_text(encoding='utf-8'))
    except ValueError: r = {'code': 1, 'stdout': '', 'stderr': '审片台代办的结果读不了'}
    with contextlib.suppress(OSError): res.unlink()
    out.write(r.get('stdout') or ''); err.write(r.get('stderr') or ''); out.flush(); err.flush()
    return int(r.get('code', 1))


# ---------- 服务这边（审片台） ----------
def _inside(p, roots):
    p = Path(p).expanduser().resolve()
    return any(p == r or r in p.parents for r in roots)


def _sha(f): return hashlib.sha256(Path(f).read_bytes()).hexdigest()


BLENDER = 'studio/skill/thinkcut-edit/assets/blender_template'
BLENDER_FIXED = ('出片.py', 'worker.py', '布局检查.py')      # Blender 工程里程序自己的文件：要和模板一字不差；场景.py、布局.json、标签.json 是 AI 写的


def _template_copy(path, roots, program, info=None):
    """项目里复制的 出片.py 能不能代跑。
    HyperFrames 工程：它和同一文件夹里与模板同名的 .py 都和模板一字不差（AI 写的是 镜头/*.html，在浏览器里跑）。
    Blender 工程（2026-11-28）：出片.py、worker.py、布局检查.py 和模板一字不差就代跑，AI 改过的 场景.py 也跑——场景.py 是 AI 写的 Python、
    在 Blender 里跑，所以整个放进专用沙盒（seatbelt()：能用显卡渲染，不联网、读不到钥匙、只能写项目和临时目录），info['sandbox'] 记上。
    以前 AI 改过 场景.py 就不代跑，后台做不了 Blender 镜头（AI 自己的沙盒挡显卡，Blender 起不来，实测）。"""
    f = Path(path).resolve()
    if not _inside(f, roots) or f.name != '出片.py' or not f.is_file(): raise ValueError(f'出片.py 不在项目文件夹里：{f}')
    for t in TEMPLATES['出片.py']:
        tdir = program / t
        if not (tdir / '出片.py').is_file(): continue
        if t == BLENDER:
            if all((f.parent / n).is_file() and _sha(tdir / n) == _sha(f.parent / n) for n in BLENDER_FIXED):
                if info is not None: info['sandbox'] = True
                return f
        elif all(_sha(x) == _sha(f.parent / x.name) for x in tdir.glob('*.py') if (f.parent / x.name).is_file()) and _sha(tdir / '出片.py') == _sha(f):
            return f
    raise ValueError('项目里的 出片.py（或它旁边程序自己的 .py）和程序里的模板不一样（改过，或是旧版模板）：不代跑。请用户在对话里让 AI 跑，或先用新模板重建')


def seatbelt(roots, home=None):
    """代办跑 AI 写的代码（Blender 的 场景.py）时套的 macOS 沙盒：显卡、字体照常（allow default），不联网（本机 unix 套接字除外），
    读不到钥匙串（文件和钥匙串服务都挡）、~/.ssh、~/.yxer、Codex 登录凭据，只能写项目文件夹和临时目录。2026-11-28 实测 Blender EEVEE 渲染正常。"""
    h = str(home or Path.home())
    q = lambda x: '"' + str(x).replace('\\', '\\\\').replace('"', '\\"') + '"'
    deny_read = ' '.join(f'(subpath {q(x)})' for x in (h + '/Library/Keychains', '/Library/Keychains', h + '/.ssh', h + '/.yxer'))
    write = ' '.join(f'(subpath {q(Path(r).resolve())})' for r in roots)
    return ('(version 1)(allow default)(deny network*)(allow network* (local unix))'
            f'(deny file-read* {deny_read} (literal {q(h + "/.codex/auth.json")}))'
            '(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc") (global-name "com.apple.security.keychaind"))'
            f'(deny file-write*)(allow file-write* {write} (subpath "/private/var/folders") (subpath "/private/tmp") (subpath "/dev"))')


def check(req, roots, policy=None, info=None):
    """单子合不合规矩：白名单程序、工作目录和参数里的路径都在允许的文件夹里。返回 (程序, 工作目录) 或报 ValueError。
    policy(单子)：这个代办文件夹另加的限制（对话框的代办不跑导出、上传，2026-11-27），不合就报 ValueError。"""
    name = str(req.get('script') or '')
    if policy: policy(req)
    program = Path(os.environ.get('THINKCUT_BROKER_PROGRAM') or PROGRAM)       # 测试用替身程序目录
    roots = [Path(r).resolve() for r in roots]
    if name in TEMPLATES: prog = _template_copy(req.get('path') or '', roots, program, info)
    elif name in SCRIPTS: prog = program / SCRIPTS[name]
    else: raise ValueError(f'{name} 不在代办名单里')
    cwd = Path(str(req.get('cwd') or '')).resolve()
    if not _inside(cwd, roots): raise ValueError(f'工作目录不在项目文件夹里：{cwd}')
    for a in req.get('argv') or []:
        for v in (str(a), str(a).split('=', 1)[-1]):
            if v.startswith(('/', '~')) or v.startswith(('./', '../')) or '/../' in v or v == '..':
                if not _inside(v if v.startswith(('/', '~')) else cwd / v, roots): raise ValueError(f'参数里的路径不在项目文件夹里：{v}')
    return prog, cwd


def _secrets():
    """服务这边知道的钥匙（只用来从输出里抹掉）。"""
    out = []
    with contextlib.suppress(Exception):
        sys.path.insert(0, str(PROGRAM / 'bin')); sys.path.insert(0, str(PROGRAM / 'core' / 'bin'))
        import doubao_credentials
        k = doubao_credentials.load_key()
        if k: out.append(k)
    with contextlib.suppress(Exception):
        import keychain
        k = keychain.get('cn.thinkcut.yixiaoer.cli', 'api-key')
        if k: out.append(k)
    return out


_procs = {}            # 代办文件夹 → 正在跑的进程
_lock = threading.Lock()


def _run_one(q, rid, req, roots, log, policy=None):
    taken = q / f'run-{rid}.json'
    try:
        info = {}; prog, cwd = check(req, roots, policy, info)
        env = {k: v for k, v in os.environ.items() if k not in (BACKGROUND, ENV_DIR, 'THINKCUT_BROKER_PROGRAM')}
        if log: log(f"代办 {req.get('script')} {' '.join(req.get('argv', [])[:2])}" + ('（专用沙盒）' if info.get('sandbox') else ''))
        cmd = [sys.executable, str(prog), *req.get('argv', [])]
        if info.get('sandbox'): cmd = ['/usr/bin/sandbox-exec', '-p', seatbelt(roots), *cmd]
        p = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', start_new_session=True)
        with _lock: _procs.setdefault(str(q), set()).add(p)
        try: so, se = p.communicate(timeout=LIMIT); code = p.returncode
        except subprocess.TimeoutExpired:
            with contextlib.suppress(Exception): os.killpg(p.pid, signal.SIGKILL)
            so, se = p.communicate(); code, se = 124, (se or '') + '停止：审片台代办超时\n'
        finally:
            with _lock: _procs.get(str(q), set()).discard(p)
        if code < 0: se = (se or '') + '停止：用户点了“停止”，这一步被结束了\n'
    except ValueError as e: code, so, se = 2, '', f'停止：审片台代办拒绝了这张单子：{e}\n'
    except Exception as e: code, so, se = 1, '', f'停止：审片台代办出错：{type(e).__name__}\n'
    for k in _secrets(): so, se = (so or '').replace(k, '[已隐藏]'), (se or '').replace(k, '[已隐藏]')
    _write(q / f'res-{rid}.json', {'code': code, 'stdout': so or '', 'stderr': se or ''})
    with contextlib.suppress(OSError): taken.unlink()


def serve_once(queue, roots, log=None, wait=False, policy=None):
    """接代办文件夹里还没接的单子，每张一个线程跑。返回接了几张（wait=True 时等它们跑完，测试用）。"""
    q = Path(queue)
    if not q.is_dir(): return 0
    threads = []
    for f in sorted(q.glob('req-*.json')):
        rid = f.stem[4:]
        try: req = json.loads(f.read_text(encoding='utf-8')); f.unlink()
        except (OSError, ValueError): continue
        _write(q / f'run-{rid}.json', {'at': time.time(), 'script': req.get('script')})
        t = threading.Thread(target=_run_one, args=(q, rid, req, roots, log, policy), daemon=True); t.start(); threads.append(t)
    if wait:
        for t in threads: t.join()
    return len(threads)


def stop_all(queue):
    """用户点“停止”：结束这个项目代办起的所有进程（连同它们的子进程）。"""
    with _lock: ps = list(_procs.get(str(Path(queue)), set()))
    for p in ps:
        with contextlib.suppress(Exception): os.killpg(p.pid, signal.SIGTERM)
    return len(ps)


# ---------- 对话框的代办（2026-11-27）：整片导出、上传发布、定稿只认用户在页面上亲手点，对话里说了也不跑 ----------
PAGE_ONLY = '只认你在页面上亲手点：整片导出在审片栏点“这一栏定了”，上传到蚁小二在发布栏点“存到蚁小二草稿”。对话里说了不算'


def chat_policy(req):
    """项目里的对话框：别的照常代办，导出、上传不跑。"""
    name = str(req.get('script') or ''); argv = [str(a) for a in req.get('argv') or []]
    sub = next((a for a in argv if not a.startswith('-')), '')
    if name == 'thinkcut_edit.py' and sub.startswith('export'): raise ValueError('导出整片' + PAGE_ONLY)
    if name == 'project.py' and sub in ('upload', 'copy-apply'): raise ValueError('上传' + PAGE_ONLY)
    if name == 'project.py' and sub == 'title-pick': raise ValueError('各平台用哪个标题只认你在发布栏亲手点（2026-12-03）；AI 只把候选写进项目文案「## 各平台标题」')
    if name == 'yxer_secure.py': raise ValueError('蚁小二' + PAGE_ONLY)


def task_policy(req):
    """子任务（2026-12-01，thinkcut/task.py）：和项目对话一样不导出、不上传；只多放行 project.py copy-apply——“写发布文案”子任务要把字写进 项目.json
    （这只是写字，存蚁小二草稿还是用户在发布栏点，正式发布在蚁小二客户端点）。"""
    name = str(req.get('script') or ''); argv = [str(a) for a in req.get('argv') or []]
    sub = next((a for a in argv if not a.startswith('-')), '')
    if name == 'project.py' and sub == 'copy-apply': return
    chat_policy(req)


def home_policy(req):
    """首页的对话框：只代办建项目、整理、存档这些（project.py，除了上传）和挪进回收站；要剪辑、做封面先“接到”那个项目，用项目的对话。"""
    name = str(req.get('script') or '')
    if name not in ('project.py', 'thinkcut_trash.py', 'thinkcut_config.py', 'library.py'):
        raise ValueError(f'首页对话只跑 project.py（开项、整理、存档）、挪进回收站、IP 配置和素材库；{name} 要在项目里做：先进那个项目，在审片台的对话里说')
    chat_policy(req)
