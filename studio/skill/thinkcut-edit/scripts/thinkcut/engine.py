# -*- coding: utf-8 -*-
"""AI 引擎：审片台后台直接调这台 Mac 上已登录的 AI 命令行处理用户提交的意见（2026-11-26 用户定）。

用户原话大意：只用 ThinkCut 一个程序，后台用 Claude Code，也能切换成 Codex，自由切换；像“AI 登录”一样调用本机已登录的 AI，
用他们的会员直接用全部功能；剪辑、动画、审片都在 ThinkCut 里完成，不用再去 Claude 桌面端挂着。

- 适配层：每种命令行 AI 一个 Adapter（找程序、查登录、拼命令、读它吐出来的 JSON 事件）。以后加别的 AI 照样加一个类、登记进 ENGINES。
- 每个项目记住自己那条会话（`审片工作台/AI引擎.json` 的 sessions），下次提交接着用；换了引擎就新开一条（新引擎不知道上一个说过什么，项目文件照常读）。
- 工作目录＝项目文件夹；提示里带上 thinkcut-edit 技能和审片台说明的位置。
- 权限收住（硬规矩：整片导出只认用户在审片台亲手点的定稿，发布由用户在蚁小二客户端点，AI 不能替用户确认）：
  Claude：--permission-mode dontAsk（没列在允许里的一律拒绝、不弹问）＋ --allowedTools 白名单 ＋ --disallowedTools 黑名单，只读用户设置以外的项目设置；
  Codex：--sandbox workspace-write（只能写项目文件夹、ThinkCut 程序数据文件夹、系统临时目录）、approval never（不卡在等批准）。
  两边都不用 --dangerously-bypass-approvals-and-sandbox / bypassPermissions。确认、采纳、定稿、发布只收审片台页面带口令（HttpOnly cookie，只在服务内存里）的请求，AI 拿不到。
- 旧的 `workbench … --wait` 挂对话方式照旧：对话里的 AI 挂着等时，提交的事交给它，不起后台 AI。
测试：THINKCUT_AI_PATH 指一个放假命令行的文件夹（空字符串＝一个 AI 都没装）；全套测试（test_all、studio/bin/run_tests.sh）都设 THINKCUT_AI_PATH，不会真起 AI。不能拿 THINKCUT_NO_OPEN 当测试标记：Mac 程序起的服务都带着它。
"""
import contextlib
import json
import os
import re
import select
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve()
SKILL = HERE.parents[2]                    # studio/skill/thinkcut-edit
PROGRAM = HERE.parents[5]                  # 程序根目录（core、studio、projects… 在这一层）
SCRIPT = SKILL / 'scripts' / 'thinkcut_edit.py'
STATES = ('未装', '未登录', '在线', '处理中', '出错')
FILE = 'AI引擎.json'                       # 项目里：审片工作台/AI引擎.json（会话 id、最近一次处理的过程要点）
STEPS = 40                                 # 过程要点最多留几条


def now(): return time.strftime('%Y-%m-%d %H:%M:%S')


# ---------- 本机设置（选哪个引擎；只存名字，不存任何账号和钥匙） ----------
def settings_file():
    if os.environ.get('THINKCUT_AI_SETTINGS'): return Path(os.environ['THINKCUT_AI_SETTINGS'])
    import sys
    sys.path.insert(0, str(PROGRAM / 'bin'))
    import thinkcut_config
    return thinkcut_config.app_dir() / 'AI引擎设置.json'


def read_settings():
    try: d = json.loads(settings_file().read_text(encoding='utf-8'))
    except (OSError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


def write_settings(**kw):
    d = {**read_settings(), **kw}; f = settings_file(); f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + '.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8'); os.replace(tmp, f); return d


# ---------- 适配层 ----------
def search_dirs():
    """去哪找 AI 命令行。Mac 程序外壳起的服务 PATH 很短，常见安装位置都看一遍。"""
    if 'THINKCUT_AI_PATH' in os.environ: return [Path(x) for x in os.environ['THINKCUT_AI_PATH'].split(os.pathsep) if x]
    h = Path.home()
    extra = [h / '.local/bin', h / '.local/node-system/bin', h / '.claude/local', h / '.npm-global/bin', h / '.bun/bin', h / '.volta/bin',
             Path('/opt/homebrew/bin'), Path('/usr/local/bin')]
    return [Path(x) for x in os.environ.get('PATH', '').split(os.pathsep) if x] + extra


def inherited_agent_var(k):
    """起审片台的是别的 AI 会话时（比如在 Claude Code 里起的）带进来的那个会话的变量：会话号、消息通道口令、入口标记……
    后台 AI 不该当成那个会话的子会话，也不该拿到它的口令（2026-11-28 实测服务从 Claude Code 里起时这些全传下去了）。CODEX_HOME 留着（Codex 认它找配置）。"""
    return k == 'CLAUDECODE' or k.startswith(('CLAUDE_CODE_', 'CLAUDE_AGENT_SDK', 'CLAUDE_PID', 'CLAUDE_EFFORT', 'CLAUDE_PREVIEW')) or (k.startswith('CODEX_') and k != 'CODEX_HOME')


class Adapter:
    id = name = binary = ''
    login_args = ()
    live_input = False          # 能不能把用户的话送进正在跑的这一轮（插话，2026-11-30）：能＝真插进去；不能＝停下这一轮、带着这句话接着跑

    def find(self):
        for d in search_dirs():
            f = d / self.binary
            if f.is_file() and os.access(f, os.X_OK): return f
        return None

    def env(self, exe, job=None, broker=None):
        """给 AI 子进程的环境：程序所在文件夹放进 PATH（node 写的命令行要找得到 node）；标明是后台 AI。
        拿不到钥匙（2026-11-26）：钥匙串当作没有、老位置的钥匙文件指到一个空文件夹；豆包识别／合成、蚁小二存草稿由审片台代办（bin/thinkcut_broker.py）。
        broker：代办文件夹（不给＝这个项目“提交 AI”用的那个；对话用自己的，2026-11-27）。"""
        e = {k: v for k, v in os.environ.items() if k not in ('THINKCUT_SECRETS_DIR', 'THINKCUT_BROKER_PROGRAM') and not inherited_agent_var(k)}
        e['PATH'] = os.pathsep.join([str(exe.parent), e.get('PATH', '/usr/bin:/bin')]); e['THINKCUT_AI_BACKGROUND'] = '1'; e['THINKCUT_NO_KEYCHAIN'] = '1'
        from . import aitools
        aitools.env_extra(e)
        e.setdefault('MCP_TIMEOUT', '120000')        # 达芬奇 MCP 起得慢（Claude 默认等 30 秒；Codex 用配置里的 startup_timeout_sec）                         # 和平时一样找得到 ffmpeg、node、hyperframes、blender（2026-11-28）
        if broker is None and job is not None: broker = broker_dir(job)
        if broker is not None:
            e['THINKCUT_BROKER_DIR'] = str(broker); e['THINKCUT_SECRETS_DIR'] = str(Path(broker) / '没有钥匙')
        return e

    def logged_in(self, exe):
        raise NotImplementedError

    def status(self):
        exe = self.find()
        if not exe: return {'id': self.id, 'name': self.name, 'installed': False, 'logged_in': False, 'state': '未装', 'path': '',
                            'why': f'这台 Mac 上没找到 {self.name} 的命令行（{self.binary}）。装好后点“重新检测”。'}
        try: ok, why = self.logged_in(exe)
        except Exception as e: ok, why = False, f'查不了登录状态：{type(e).__name__}'
        return {'id': self.id, 'name': self.name, 'installed': True, 'logged_in': ok, 'path': str(exe), 'state': '在线' if ok else '未登录',
                'why': '' if ok else (why or f'{self.name} 的命令行还没登录：点“登录”，在弹出的终端里用你自己的账号登录。')}

    def login_cmd(self, exe): return ' '.join([_q(str(exe)), *self.login_args])

    def command(self, exe, prompt, cwd, session, writable, model='', stream=False, system='', plugins=(), images=(), live=False):
        """返回 (命令, 新会话 id 或 None)。images：用户贴的图片（项目里的完整路径，2026-11-30）；live：话从标准输入一条一条送（插话用，只有 live_input 的 AI 才行，prompt 不放进命令）。system：放进系统提示的规矩（能放的 AI 才放，用户的话就能以斜杠命令开头，2026-11-27）；plugins：另加载的技能插件文件夹。session：接着用的会话 id（None＝新开）；model：设置里填的模型（空＝用这个 AI 自己的默认）；
        stream：对话框用，回复一个字一个字吐出来（能做到的 AI 才做，2026-11-27）。"""
        raise NotImplementedError

    def parse(self, ev):
        """一条 JSON 事件 → [(种类, 内容)]：session 会话 id；step 过程要点；final 最后说的话；error 出错原话。"""
        raise NotImplementedError


def _q(s): return "'" + s.replace("'", "'\\''") + "'"


def _run(argv, env, timeout=15):
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)


class Claude(Adapter):
    id, name, binary = 'claude', 'Claude Code', 'claude'
    login_args = ('auth', 'login')
    live_input = True           # 2026-11-30 实测 2.1.316：--input-format stream-json 时，干活中途写进标准输入的话，它跑完手上这个工具就读到、在同一轮里改口；
                                # 加 --replay-user-messages 它读到时会回显一条（程序靠这个知道插话被读到了）；插得太晚（这一轮已做完）它另起一轮接着回。
    ALLOW = ['Read', 'Glob', 'Grep', 'Edit(./**)', 'Skill', 'TodoWrite',
             'Bash(python3 *)', 'Bash(ls *)', 'Bash(ffprobe *)', 'Bash(ffmpeg *)', 'Bash(mkdir *)', 'Bash(yxer-safe *)',
             'Bash(wc *)', 'Bash(grep *)', 'Bash(rg *)', 'Bash(head *)', 'Bash(tail *)', 'Bash(sed -n *)', 'Bash(cat *)', 'Bash(find *)']      # 只读的；命令都在沙盒里跑
    DENY = ['Bash(*yxer publish*)', 'Bash(*yxer-safe publish*)', 'Bash(* publish *)', 'Bash(security *)', 'Bash(*security find*)', 'Bash(*keychain*)',
            'Bash(curl *)', 'Bash(wget *)', 'Bash(rm *)', 'WebFetch', 'Read(~/.ssh/**)', 'Read(~/.yxer/**)', 'Read(**/secrets/**)']

    def logged_in(self, exe):
        r = _run([str(exe), 'auth', 'status'], self.env(exe))
        try: d = json.loads(r.stdout)
        except ValueError: d = {}
        if d.get('loggedIn'): return True, ''
        return False, 'Claude Code 的命令行还没登录（Claude 桌面端的登录它用不了）：点“登录”，在弹出的终端里登录你的 Claude 账号。'

    # Claude Code 自带沙盒（2026-11-26 实测 2.1.316）：命令放进 macOS 沙盒、不联网（外网、本机回环都不通）、只能写工作目录和下面列的；
    # 钥匙串靠 denyRead 钥匙串文件夹挡住（实测 AI 自己用 ctypes 读返回 -25300“找不到”）。不开沙盒就起不来时直接失败（failIfUnavailable），不退回没沙盒的跑法。
    DENY_READ = ['~/Library/Keychains', '/Library/Keychains', '~/.ssh', '~/.yxer', '~/.codex/auth.json']

    def sandbox(self, writable):
        return {'language': '简体中文',                                                    # Claude Code 自己的“回复语言”设置（2026-11-28：只靠提示，接着英文的旧会话时仍回英文）
                'sandbox': {'enabled': True, 'failIfUnavailable': True, 'allowUnsandboxedCommands': False,
                            'filesystem': {'denyRead': self.DENY_READ, 'allowWrite': [str(x) for x in writable],
                                           'denyWrite': [str(PROGRAM), str(PROGRAM.resolve())]}}}      # 程序文件夹不能写：代办在沙盒外跑的就是它

    @staticmethod
    def edit_rules(writable):
        """能写的文件夹再按完整路径放行一遍写文件（Write、Edit）。只有 Edit(./**) 时，AI 用 Bash cd 到子文件夹以后“./”跟着变，
        之后写项目里别处的文件（比如 审片工作台/tmp/ 里的脚本）全被拒，这次处理就干不下去了
        （2026-11-29 QA走查实测：对话里让它整理素材，cd 进 01_原始素材 后 Write 被拒；用真 Claude Code 复现、加这条后通过）。范围没变大：还是这几个文件夹。"""
        out = []
        for w in writable:
            r = f'Edit(/{Path(w).resolve()}/**)'            # //开头＝完整路径（Claude Code 权限规则的写法）
            if r not in out: out.append(r)
        return out

    def command(self, exe, prompt, cwd, session, writable, model='', stream=False, system='', plugins=(), images=(), live=False):
        """图片：给完整路径让它用 Read 看（Read 本来就放行，只读）。技能和 MCP 两边一样（aitools，2026-11-28）：ThinkCut 技能插件总是带上（提交 AI 以前没带），MCP 只用白名单（--strict-mcp-config）。"""
        from . import aitools
        plugins = list(dict.fromkeys([aitools.plugin_dir(), *plugins]))
        new = None
        if not session: new = session = str(uuid.uuid4())
        if images: prompt = with_images(prompt, images)
        head = [str(exe), '-p', '--input-format', 'stream-json', '--replay-user-messages'] if live else [str(exe), '-p', prompt]
        argv = [*head, '--output-format', 'stream-json', '--verbose',
                '--permission-mode', 'dontAsk', '--permission-prompts', 'none', '--setting-sources', 'project',
                '--settings', json.dumps(self.sandbox(writable), ensure_ascii=False),
                '--allowedTools', *self.ALLOW, *self.edit_rules(writable), *aitools.claude_allow(), '--disallowedTools', *self.DENY, *aitools.claude_deny(),
                *(['--session-id', session] if new else ['--resume', session]), *(['--model', model] if model else []),
                *(['--include-partial-messages'] if stream else []), *aitools.claude_args(),
                *(['--append-system-prompt', system] if system else []), *[x for d in plugins for x in ('--plugin-dir', str(d))]]
        return argv, new

    @staticmethod
    def user_line(text):
        """live 时送进标准输入的一条用户的话。"""
        return json.dumps({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'text', 'text': text}]}}, ensure_ascii=False) + '\n'

    def parse(self, ev):
        t = ev.get('type'); out = []
        if t == 'user' and not ev.get('parent_tool_use_id'):          # --replay-user-messages：它读到了我们送进去的话（工具结果不算）
            for c in (ev.get('message') or {}).get('content') or []:
                if isinstance(c, dict) and c.get('type') == 'text': out.append(('heard', c.get('text') or ''))
            return out
        if ev.get('session_id') and t in ('system', 'result'): out.append(('session', ev['session_id']))
        if t == 'system' and ev.get('subtype') == 'compact_boundary':          # /compact 压缩了前面的对话（之后它会重放最后留下的那条旧回复，不算新说的）
            m = ev.get('compact_metadata') or {}; out.append(('compact', f"{(m.get('pre_tokens') or 0) / 1000:.1f}k → {(m.get('post_tokens') or 0) / 1000:.1f}k"))
            return out
        if t == 'stream_event':                            # --include-partial-messages：正在说的话，一小段一小段来
            e = ev.get('event') or {}; d = e.get('delta') or {}
            if e.get('type') == 'content_block_delta' and d.get('type') == 'text_delta' and d.get('text'): out.append(('delta', d['text']))
        elif t == 'assistant':
            for c in (ev.get('message') or {}).get('content') or []:
                if c.get('type') == 'text' and c.get('text', '').strip(): out.append(('say', c['text']))
                elif c.get('type') == 'tool_use': out.append(('step', tool_step(c.get('name', ''), c.get('input') or {})))
        elif t == 'result':
            out.append(('turn_end', ''))
            if ev.get('is_error') or ev.get('subtype') not in (None, 'success'): out.append(('error', str(ev.get('result') or ev.get('subtype') or '')))
            elif ev.get('result'): out.append(('final', str(ev['result'])))
        return out


class Codex(Adapter):
    id, name, binary = 'codex', 'Codex', 'codex'
    login_args = ('login',)

    def logged_in(self, exe):
        r = _run([str(exe), 'login', 'status'], self.env(exe))
        text = (r.stdout + r.stderr).strip()
        if r.returncode == 0 and 'logged in' in text.lower() and 'not logged' not in text.lower(): return True, ''
        return False, 'Codex 的命令行还没登录：点“登录”，在弹出的终端里登录你的 ChatGPT 账号。'

    def command(self, exe, prompt, cwd, session, writable, model='', stream=False, system='', plugins=(), images=(), live=False):
        """图片用 Codex 自己的图片参数（--image=路径，一张一个；写成 = 的形式免得把后面的话当成图片），话里也写上路径。"""
        if images: prompt = with_images(prompt, images)
        if system: prompt = system + '\n\n用户说：' + prompt          # Codex exec 没有系统提示参数，规矩照旧放在前面（它本来也不认斜杠命令）
        cfg = [*(['-m', model] if model else []), '-c', 'sandbox_mode="workspace-write"', '-c', 'approval_policy="never"', '-c', 'sandbox_workspace_write.network_access=false',
               '-c', 'sandbox_workspace_write.writable_roots=' + json.dumps([str(x) for x in writable], ensure_ascii=False)]
        from . import aitools
        cfg += aitools.codex_args()                  # 只带白名单技能和 MCP，关掉插件、连接器、浏览器、操控电脑（2026-11-28）
        cfg += [f'--image={x}' for x in images]
        if session: return [str(exe), 'exec', 'resume', session, '--json', '--skip-git-repo-check', *cfg, prompt], None
        return [str(exe), 'exec', '--json', '--skip-git-repo-check', '--sandbox', 'workspace-write', '-C', str(cwd), *cfg, prompt], None

    def parse(self, ev):
        t = ev.get('type'); it = ev.get('item') or {}; k = it.get('type') or it.get('item_type'); out = []
        if t == 'thread.started' and ev.get('thread_id'): out.append(('session', ev['thread_id']))
        elif t == 'item.started' and k == 'command_execution': out.append(('step', cmd_step(it.get('command', ''))))
        elif t == 'item.completed':
            if k == 'agent_message' and it.get('text', '').strip(): out.append(('say', it['text']))
            elif k == 'file_change': out.append(('step', '改了 ' + '、'.join(Path(str(c.get('path', ''))).name for c in it.get('changes') or [] if c.get('path'))))
            elif k == 'command_execution' and it.get('exit_code') not in (None, 0) and 'workbench' in str(it.get('command', '')):
                out.append(('step', '回写没成功，AI 在换办法'))
        elif t in ('turn.failed', 'error'):
            e = ev.get('error'); out.append(('error', str((e or {}).get('message') if isinstance(e, dict) else e or ev.get('message') or '')))
        return out


ENGINES = {a.id: a for a in (Claude(), Codex())}


def with_images(prompt, images):
    """用户贴的图片：在话后面写上完整路径（Claude 用 Read 看；Codex 另用 --image 带上，路径也写上方便它引用）。"""
    return str(prompt) + '\n（ThinkCut：用户贴了图片，先看图再回答——用 Read 打开：）\n' + '\n'.join(f'  {x}' for x in images)       # 以后加别的命令行 AI：写一个 Adapter、登记在这里


# ---------- 过程要点：把工具调用说成人话（不贴原始日志） ----------
def cmd_step(cmd):
    c = cmd if isinstance(cmd, str) else ' '.join(map(str, cmd))
    m = re.match(r'\s*(?:/bin/)?(?:ba|z)?sh\s+-l?c\s+(["\'])(.*)\1\s*$', c, re.S)
    if m: c = m[2]                                     # Codex 把命令包在 /bin/zsh -lc "…" 里
    m = re.search(r'--(reply|rewrite|publish|withdraw)\s+["\']?([^\s"\']+)', c)
    if 'workbench' in c and m:
        what, x = m[1], m[2]
        if what == 'reply' and '问你' in c: return f'向你提了个问题（{x}），等你在审片台回答'
        return {'reply': f'回复了 {x}', 'rewrite': f'交了 {x} 的改写建议，等你逐处采纳', 'publish': f'发布到“{x}”栏', 'withdraw': f'撤回了 {x}'}[what]
    if 'workbench' in c and '--list' in c: return '读了审片台上的意见'
    if 'thinkcut_edit.py' in c:
        m = re.search(r'thinkcut_edit\.py["\']?\s+(\S+)', c); return f'运行剪辑程序：{m[1]}' if m else '运行剪辑程序'
    if re.search(r'\b(cat|sed|head|tail|rg|grep|ls|find|nl|wc)\b', c):
        names = [Path(x).name for x in re.findall(r"[\w./\u4e00-\u9fff -]*?[\w\u4e00-\u9fff-]+\.(?:md|json|py|txt|srt|html)\b", c)]
        names = list(dict.fromkeys(n.strip() for n in names if n.strip()))
        return ('读了 ' + '、'.join(names[:3])) if names else ('查了 ' + ('项目里的文字' if re.search(r'\b(rg|grep)\b', c) else '项目文件夹'))
    if re.match(r'\s*python3?\s+(-\s|-c\b|-\s*<<)', c): return '运行一小段脚本核对结果'
    return '运行：' + re.sub(r'\s+', ' ', c)[:60]


def tool_step(name, inp):
    if name == 'Bash': return inp.get('description') or cmd_step(inp.get('command', ''))
    if name in ('Read', 'Glob', 'Grep'): return '读了 ' + (Path(str(inp.get('file_path') or inp.get('path') or inp.get('pattern') or '')).name or '项目文件')
    if name in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit'): return '改了 ' + Path(str(inp.get('file_path') or '')).name
    if name == 'Skill': return f"看了技能说明 {inp.get('skill') or inp.get('name') or ''}".strip()
    if name == 'TodoWrite': return '列了要做的几件事'
    return f'用了 {name}'


def first_line(text, n=80):
    t = re.sub(r'\s+', ' ', str(text or '')).strip()
    return t if len(t) <= n else t[:n - 1] + '…'


def _inner(s):
    """AI 命令行常把服务端的 JSON 报错原样包一层：取最里面那句 message。"""
    for _ in range(3):
        try: d = json.loads(s)
        except ValueError: break
        m = d.get('error') if isinstance(d, dict) else None
        m = m.get('message') if isinstance(m, dict) else d.get('message') if isinstance(d, dict) else None
        if not isinstance(m, str): break
        s = m
    return s


def humane(engine, raw, code=None):
    """出错说人话。"""
    s = _inner(str(raw or '')); low = s.lower(); nm = ENGINES[engine].name if engine in ENGINES else 'AI'
    m = re.search(r"['‘`]([\w.:-]+)['’`] model is not supported|model[^\w]+([\w.:-]+)[^\w]+(?:is )?not (?:supported|found|available)", s, re.I)
    if m or 'model_not_found' in low or 'model not found' in low:
        x = (m and (m[1] or m[2])) or ''
        return f'{nm} 用的模型{f"（{x}）" if x else ""}你的账号用不了：打开“设置”，在 {nm} 的“模型”里填一个能用的（留空＝用 {nm} 自己的默认）。'
    if any(k in low for k in ('not logged in', '/login', 'please log in', 'authentication', 'unauthorized', '401', 'login required')):
        return f'{nm} 没登录或登录过期了：打开“设置”，点 {nm} 旁边的“登录”。'
    if re.search(r'hit your .*limit|\b\d+-hour limit|weekly limit|usage limit|out of (?:extra )?usage|credit balance', low) or any(k in low for k in ('rate limit', 'quota', '429', 'too many requests', 'limit reached')):
        which = '5 小时额度' if '5-hour' in low else '本周额度' if 'weekly' in low else '会员额度'
        when = reset_time(s)
        return (f'{nm} 的 {which}用完了' + (f'，{when}恢复' if when else '（或一下子用得太快）') + '。'
                f'怎么办：等' + ('到那时' if when else '一会儿') + f'再发；急的话到“设置”里换成另一个 AI（{other_name(engine)}）。')
    if any(k in low for k in ('prompt is too long', 'context length', 'context window', 'too many tokens', 'maximum context')):
        return f'{nm} 这段对话太长、装不下了。怎么办：输入 /compact 压缩前面的对话再说；还不行就点右上角垃圾桶清空，新开一段。'
    if any(k in low for k in ('overloaded', '529', '500 ', 'internal server error', 'service unavailable', '503', 'bad gateway', '502')):
        return f'{nm} 的服务器这会儿太忙或出故障了（不是你这边的问题）。怎么办：过一两分钟点“重新发送”；一直这样就到“设置”里换一个 AI。'
    if any(k in low for k in ('enotfound', 'network', 'connection', 'timed out', 'econnrefused', 'offline')):
        return f'{nm} 连不上网络。怎么办：检查一下网络，连上后点“重新发送”。'
    if s.strip(): return f'{nm} 出错了，它的原话是：「{first_line(s, 120)}」。怎么办：点“重新发送”再试一次；还不行，到“设置”里点“重新检测”，或换一个 AI。'
    return f'{nm} 意外退出了（返回码 {code}）。怎么办：再试一次；还不行就到“设置”里换一个 AI。'


def other_name(engine):
    return next((a.name for k, a in ENGINES.items() if k != engine), '另一个 AI')


def reset_time(s):
    """“resets 12:10am (Asia/Taipei)”“resets at 3pm”“resets Dec 2, 5am” → 中文说法；认不出就空。"""
    m = re.search(r'resets?\s+(?:at\s+)?(?:(\w{3,9})\s+(\d{1,2}),?\s+)?(\d{1,2})(?::(\d{2}))?\s*([ap]m)?', s, re.I)
    if not m: return ''
    mon, day, h, mi, ap = m.groups(); h = int(h); mi = mi or '00'
    if ap: h = h % 12 + (12 if ap.lower() == 'pm' else 0)
    part = '凌晨' if h < 6 else '上午' if h < 12 else '中午' if h < 13 else '下午' if h < 18 else '晚上'
    hh = h if h <= 12 else h - 12
    months = {m_: i for i, m_ in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
    date = f'{months[mon[:3].lower()]} 月 {int(day)} 日' if mon and mon[:3].lower() in months else ''
    return f'{date}{part} {hh}:{mi}'


# ---------- 状态（带缓存：查登录要起一次命令行） ----------
_cache = {}
_cache_lock = threading.Lock()
TTL = 30


_refreshing = set()


def _refresh(eid):
    try:
        st = ENGINES[eid].status()
        with _cache_lock: _cache[eid] = (time.time(), st)
    finally:
        with _cache_lock: _refreshing.discard(eid)


def engine_status(eid, fresh=False):
    """查一个引擎装没装、登没登录。查过的先用旧结果，过期了在后台再查一次（页面每 3 秒来拿数据，不让它等命令行）；fresh＝现在就查。"""
    with _cache_lock:
        c = _cache.get(eid)
        if c and not fresh:
            if time.time() - c[0] >= TTL and eid not in _refreshing:
                _refreshing.add(eid); threading.Thread(target=_refresh, args=(eid,), daemon=True).start()
            return c[1]
        _refreshing.add(eid)
    _refresh(eid)
    with _cache_lock: return _cache[eid][1]


def all_status(fresh=False):
    return [engine_status(e, fresh) for e in ENGINES]


def chosen():
    """用哪个引擎：设置里选的；没选过就用第一个已登录的，再没有就第一个装了的，都没有给 claude。"""
    s = read_settings().get('engine')
    if s in ENGINES: return s
    sts = all_status()
    return next((x['id'] for x in sts if x['logged_in']), None) or next((x['id'] for x in sts if x['installed']), None) or 'claude'


def choose(eid):
    if eid not in ENGINES: raise ValueError('不认识的 AI：' + str(eid))
    write_settings(engine=eid); return engine_status(eid, fresh=True)


MODEL_OK = re.compile(r'[A-Za-z0-9._:\-\[\]]{1,80}')


def model_of(eid): return str((read_settings().get('models') or {}).get(eid) or '')


def set_model(eid, model):
    """设置里给某个 AI 指定模型（空＝用它自己的默认）。只存模型名字。"""
    if eid not in ENGINES: raise ValueError('不认识的 AI：' + str(eid))
    model = str(model or '').strip()
    if model and not MODEL_OK.fullmatch(model): raise ValueError('模型名字只能是字母、数字和 . _ - : 这几个符号')
    ms = dict(read_settings().get('models') or {}); ms[eid] = model
    if not model: ms.pop(eid)
    write_settings(models=ms); return model


def ready():
    st = engine_status(chosen()); return st if st['logged_in'] else None


def login(eid):
    """在终端里跑登录命令（账号由用户自己登，程序不碰密码）。测试（设了 THINKCUT_AI_PATH）时只返回命令不弹终端。"""
    if eid not in ENGINES: raise ValueError('不认识的 AI：' + str(eid))
    a = ENGINES[eid]; exe = a.find()
    if not exe: raise ValueError(f'这台 Mac 上没装 {a.name} 的命令行，装好再登录')
    cmd = a.login_cmd(exe); opened = False
    if 'THINKCUT_AI_PATH' not in os.environ:      # 不能看 THINKCUT_NO_OPEN：Mac 程序起的服务都带着它（2026-11-26 设置页误报“未装”）
        path = os.pathsep.join([str(exe.parent), '/usr/bin', '/bin'])
        script = f'export PATH={_q(path)}:"$PATH"; {cmd}'
        with contextlib.suppress(Exception):
            opened = subprocess.run(['osascript', '-e', 'tell application "Terminal" to activate', '-e',
                                     f'tell application "Terminal" to do script {json.dumps(script)}'], timeout=15, capture_output=True).returncode == 0
    with _cache_lock: _cache.pop(eid, None)
    return {'cmd': cmd, 'opened': opened}


# ---------- 项目里的记录 ----------
def project_file(job): return job.dir / '审片工作台' / FILE


def load(job):
    try: d = json.loads(project_file(job).read_text(encoding='utf-8'))
    except (OSError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


def save(job, d):
    f = project_file(job); f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + '.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8'); os.replace(tmp, f)


def broker_dir(job): return job.dir / '审片工作台' / '代办'        # 后台 AI 交给审片台代办的单子（见 bin/thinkcut_broker.py）


def workdir(job):
    """AI 的工作目录：项目文件夹（标准项目是 02_制作/自动剪辑 往上两层；口播阶段就是给的那个文件夹）。"""
    from . import board
    with contextlib.suppress(Exception):
        pd = board.project_dir(job)
        if pd: return Path(pd)
    return job.dir


def writable_dirs(job):
    """后台 AI 能写的：项目文件夹、系统临时目录。不给程序文件夹和 ~/Library/Application Support/ThinkCut（环境运行副本在那里，
    代办在沙盒外跑的就是它们；要写那里的程序都经代办跑）。"""
    out = [workdir(job), job.dir, Path(tempfile.gettempdir())]
    seen = []
    for x in out:
        if x not in seen: seen.append(x)
    return seen


RULES = """你是 ThinkCut · 思刻 审片台的后台 AI（{name}）。用户刚在审片台点了“提交 AI”，现在没有人在对话里看着你，你做的事会实时显示在审片台“AI 正在做什么”里。
规矩（必须照做）：
1. 只处理下面清单里的事；逐项处理、逐项用命令回写（--reply／--rewrite／--publish），回写后页面上马上能看到。
2. 要问用户：用 --reply 编号 --status 问你 --note "问题" --options "A …|B …"（文稿栏是 --reply 稿N --status 问你 …），问完这一件就算处理了，接着做别的，不要等回答。用户在审片台回答后会再提交给你。
3. 不能替用户确认（可以／选这个／定稿／采纳）；不导出整片；不发布（禁止 yxer publish，上传只存蚁小二草稿，正式发布由用户在蚁小二客户端点）；不读、不打印、不改任何钥匙和密钥（钥匙串、secrets 文件夹）；不用 curl 冒充审片台页面。
   你这里拿不到钥匙、命令不联网、连不上本机达芬奇：我们自己的程序照常运行就行——豆包识别／合成（transcribe_video.py、doubao_tts.py、doubao_direct_asr.py）、yxer-safe、要连达芬奇的（thinkcut_edit.py 除 workbench 回写以外的命令、edit_project.py、broll.py、fx.py、project.py）、生图（thinkcut_cover.py）、项目里的 出片.py（HyperFrames 的没改过；Blender 的 场景.py 可以改）——它们会自动交给审片台代办、把结果给你。不要想办法自己去读钥匙、自己连达芬奇或联网；你自己写的临时脚本连不上这些。代办拒绝了的（比如 出片.py 被改过），--reply 告诉用户原因，接着做别的。
4. 不直接改文案文件 03_成片/*.md：文稿的改写一律用 --rewrite 交建议，用户点“采纳”才写进去。
5. 先读剪辑技能说明 {skill}/SKILL.md，和 {skill}/references/审片工作台.md 里“每一栏怎么用”“文稿栏”两节；涉及哪一步再读那一步的说明。{helpers}
6. 审片台命令：python3 "{script}" workbench "{jobdir}" <参数>（工作目录就是项目文件夹 {cwd}）。临时文件（比如 --rewrite 用的改写 JSON）放 {tmp}，别放在项目文件夹别处。
7. 全部做完后，用一两句中文大白话说你做了什么、还有什么要用户看（这句话会显示给用户）。运行命令时附的简短说明（description）也用中文，它会显示在“AI 正在做什么”里。
8. {lang}
9. {tools}
10. {nav}
"""


LANG = ('语言：给用户看的文字一律用简体中文——最后的回复、做事过程中说的每一句话、运行命令附的说明（description）、列的待办都是；'
        '不要用英文（2026-11-28 用户反馈后台 AI 常回英文）。命令、文件名、代码照原样写。')


def tools_note(tmp):
    """后台 AI 常卡住的三件事给现成办法（2026-11-28 查 261114 真记录：沙盒里 pgrep 拿不到进程、带三引号的 python3 - <<EOF 被权限拒、主线没空画面轨时自己写脚本连达芬奇连不上）。"""
    broll = PROGRAM / 'core' / 'bin' / 'broll.py'
    return ('这几件事有现成办法，别自己另想：'
            f'①多行 Python：先用 Write 把脚本写到 {tmp} 里（比如 {tmp}/核对.py），再 python3 -I "那个文件"；不要用 python3 - <<EOF 或很长的 python3 -c（带三引号、括号的会被权限规则直接拒绝）。'
            f'②查达芬奇开没开、当前工程和时间线、有几条画面轨：python3 "{SCRIPT}" resolve-status（只读，交给审片台代办）；沙盒里 pgrep、ps 看不到进程，别用；也别自己写脚本连达芬奇（沙盒里连不上）。'
            f'③配 B-roll 时 apply 报“没有叠加层下方的空闲主选轨”（主线只有口播一条画面轨）：python3 "{broll}" add-track --project-dir <B-roll 工程> --timeline <主线>，'
            '先不加 --apply 看演练，再加 --apply（只加一条空画面轨并保存工程，交给代办），然后重新 apply；它说上面有花字等叠加轨不能加，就照它说的请用户手动插。'
            + '⑤Blender：AI 这边直接开 Blender 起不来（沙盒挡显卡）。改好 场景.py（布局.json、标签.json）后用 出片.py --冒烟／--样张／--shot，会交给代办在专用沙盒里跑；'
            '别改 出片.py、worker.py、布局检查.py（改了代办不跑）。截图同理：用 出片.py --样张、thinkcut_edit.py anim-stills／snap（代办），沙盒里直接开 Chrome 起不来。'
            '⑥写程序文件夹或配置档的都有命令：素材库写索引 library.py add-project／notes，交反馈单 thinkcut_feedback.py submit，导航条出片 navigation.py render，新建 IP thinkcut_config.py new——照常运行，会自动交给代办。'
            + davinci_note())


def davinci_note():
    """达芬奇 MCP 开着时（2026-11-28 用户定）告诉 AI 怎么用、哪些不用它。"""
    from . import aitools
    try: on = aitools._policy().NAME in aitools.allowed_mcp()
    except Exception: on = False
    if not on: return ''
    return ('④达芬奇 MCP（davinci-resolve）开着，经 ThinkCut 护栏：看工程、时间线、轨道、片段、标记、媒体池直接用它（只读的随时可以）；'
            '改动尽量少、做完说清改了什么——它每改一次时间线会自动多存一条“<名字>_archived_vNN”备份时间线（同一次处理并成一条），别去删，下次交付或建审核线时程序会收掉。'
            '设速度、交付口播、配 B-roll、花字音效、建审核线、导出这些一律走 ThinkCut 程序（会交给代办），不用 MCP 做；'
            '渲染导出、删除、切换工程或项目库、装插件被护栏拦，不要想办法绕；别处正在写达芬奇时写操作会被拒，等一会儿再试或告诉用户。')


def nav_note():
    """用户的叫法（2026-11-29 261114：用户在对话里说了两次“把时间线加上”，AI 都当成达芬奇时间线，其实要的是章节导航条）。提交 AI、对话侧栏两处固定提示都带。"""
    nav = PROGRAM / 'chapters' / 'scripts' / 'navigation.py'
    return ('叫法：用户说“时间线”“导航条”“章节条”“进度条”（“把时间线加上”“加个进度条”“上面那条怎么没了”），指的都是**章节导航条**——成片画面顶上按章节分段、带短标签的那条进度条，'
            '不是达芬奇里的时间线。只有明说“达芬奇时间线”“审核线”“主线”“轨道”时才是达芬奇里的线；真拿不准用一句话问清再做。'
            f'章节导航条的做法（细则 {PROGRAM}/chapters/SKILL.md）：①python3 "{SCRIPT}" nav-draft "<项目文件夹>" --chapter "短标签@从哪开始" --chapter …（每章一个，短标签两到五个字，'
            '“从哪开始”写秒数或口播里的一句原话）写出 导航/project.json，章节名马上显示在审片栏全文的小标题上，用户能直接改；'
            f'②python3 "{nav}" validate、再 render 出条（先 python3 "{SCRIPT}" nav-target "<项目文件夹>" 看画布、条高、帧率、覆盖区间）；'
            f'③python3 "{SCRIPT}" nav "<项目文件夹>" <导航条文件> 放进成片；④已有审核线的建新一版审核线（review）把导航条带上。'
            '用户让“加上”就从①做到④；用户在审片栏点的“添加章节导航条”只做①，等用户点“确认文字，出导航条”再做②③④。')


HELPERS_NOTE = '另外带了 hyperframes、hyperframes-cli 两个技能，只当 HyperFrames 网页写法的参考：和 ThinkCut 的说明、模板冲突时照 ThinkCut 的；不跑 npx、hyperframes init／add／usage／events 这类联网或改模板的命令。'


def prompt(job, eid, brief):
    tmp = job.dir / '审片工作台' / 'tmp'; tmp.mkdir(parents=True, exist_ok=True)
    return RULES.format(name=ENGINES[eid].name, skill=SKILL, script=SCRIPT, jobdir=job.dir, cwd=workdir(job), tmp=tmp, helpers=HELPERS_NOTE, lang=LANG, tools=tools_note(tmp), nav=nav_note()) + '\n清单：\n' + brief


# ---------- 后台处理（审片台服务里一个项目一个） ----------
class Runner:
    """用户点“提交 AI”（且没有对话里的 AI 挂着 --wait）→ 起后台 AI 处理这一批；处理中又提交的，处理完接着做下一批。
    brief(got)：把这一批要处理的事印成清单（workbench.report 的字），pick()：标记 AI 接了并返回这一批；unsend(col)：停了／出错时退回“待提交”。"""

    def __init__(self, job, brief, pick, pending, unsend, alive=lambda: None, blocked=lambda: False):
        self.job, self.brief, self.pick, self.pending, self.unsend, self.alive, self.blocked = job, brief, pick, pending, unsend, alive, blocked
        self.lock = threading.Lock(); self.proc = None; self.thread = None; self.stopping = False; self.waiting = None
        self.tidy = None; self.log = None             # tidy：每轮做完收一次时间线（workbench.Tidy，审片台服务给）；log：这一轮的原始记录

    def busy(self):
        return bool(self.thread and self.thread.is_alive())

    def kick(self, wait=False):
        """有已提交、还没人接的事就开始处理。返回 True＝交给后台 AI 了（或它正在处理，做完会接着做）。"""
        with self.lock:
            if self.busy(): return True
            if not ready(): return False
            if self.blocked():                   # 对话框正在用同一条会话（2026-11-27）：等它说完再接着做，不同时起两个 AI
                if not (self.waiting and self.waiting.is_alive()):
                    self.waiting = threading.Thread(target=self._after_block, daemon=True); self.waiting.start()
                return True
            self.stopping = False
            self.thread = threading.Thread(target=self._loop, daemon=True); self.thread.start()
        if wait: self.thread.join()
        return True

    def _after_block(self):
        while self.blocked(): time.sleep(0.5)
        self.kick()

    def stop(self):
        """用户点“停止”：结束 AI 进程（连同它起的子进程）和审片台替它代办的程序，这一批没处理完的退回“待提交”。"""
        self.stopping = True; p = self.proc
        with contextlib.suppress(Exception):
            import sys
            sys.path.insert(0, str(PROGRAM / 'bin')); import thinkcut_broker
            thinkcut_broker.stop_all(broker_dir(self.job))
        kill(p)
        if self.thread: self.thread.join(10)
        return {'stopped': True}

    def _loop(self):
        while not self.stopping:
            got = self.pick()
            if not got: return
            self._run(got)

    def _record(self, fn):
        d = load(self.job); fn(d); save(self.job, d); return d

    def _step(self, kind, text):
        def f(d):
            r = d.setdefault('run', {}); st = r.setdefault('steps', []); t = first_line(text, 140)
            if st and st[-1]['kind'] == kind and st[-1]['text'].split(' ×')[0] == t:          # 一样的事连着做：合成一条“×N”
                n = int((st[-1]['text'].split(' ×')[1:] or ['1'])[0]) + 1; st[-1].update(at=now(), text=f'{t} ×{n}')
            else: st.append({'at': now(), 'kind': kind, 'text': t})
            r['steps'] = st[-STEPS:]
        self._record(f); self.alive()

    def _run(self, got):
        eid = chosen(); a = ENGINES[eid]; exe = a.find(); cols = sorted({c for c, _ in got}); items = [i for _, i in got]
        rec = load(self.job); sess = rec.get('sessions') or {}
        if rec.get('engine_last') and rec.get('engine_last') != eid: sess = {}          # 换了引擎：新开会话（项目文件照常读）
        session = (sess.get(eid) or {}).get('id')
        n = int((rec.get('run') or {}).get('n') or 0) + 1
        run = {'n': n, 'engine': eid, 'name': a.name, 'columns': cols, 'items': items, 'state': '处理中', 'started': now(), 'steps': [], 'resumed': bool(session)}
        self._record(lambda d: d.update(run=run, engine_last=eid, sessions=sess))
        self._step('step', f"{a.name} 接手：{'、'.join(items)}" + ('（接着上次的会话）' if session else '（新开会话）'))
        text = prompt(self.job, eid, self.brief(got))
        before = self._tidy_before()
        state, err, final, said = self._exec(a, exe, text, session, eid)
        if state == '出错' and session and not said:          # 接不上上次的会话（被删了、过期了）：新开一条再试一次
            self._step('step', '上次的会话接不上，新开一条重试')
            self._record(lambda d: d.setdefault('sessions', {}).pop(eid, None))
            state, err, final, said = self._exec(a, exe, text, None, eid)
        msg = self._tidy_after(before)
        if msg: self._step('step', msg)
        left = [i for i in items if i in self.pending()]
        if state != '完成' or left:
            for c in cols: self._safe_unsend(c)
        def f(d):
            r = d.setdefault('run', {}); r.update(state=state, ended=now(), summary=first_line(final, 300) if final else '', error=err, left=left)
        self._record(f); self.alive()

    def _tidy_before(self):
        with contextlib.suppress(Exception):
            return self.tidy.before() if self.tidy else None

    def _tidy_after(self, before):
        with contextlib.suppress(Exception):
            return self.tidy.after(before, self.log) if self.tidy else ''
        return ''

    def _safe_unsend(self, c):
        with contextlib.suppress(Exception): self.unsend(c)

    def _exec(self, a, exe, text, session, eid):
        argv, new = a.command(exe, text, workdir(self.job), session, writable_dirs(self.job), model_of(eid),
                              system=LANG if a.id == 'claude' else '')      # Claude：语言规矩也放进系统提示，管住过程中说的话（Codex 的在上面的规矩里）
        if new: self._record(lambda d: d.setdefault('sessions', {}).__setitem__(eid, {'id': new, 'at': now()}))
        log = self.job.dir / '审片工作台' / 'AI记录' / f'{time.strftime("%Y%m%d-%H%M%S")}-{eid}.jsonl'
        self.log = log
        got = {'final': '', 'said': False}

        def on(kind, val):
            if kind == 'session': self._record(lambda d, v=val: d.setdefault('sessions', {}).__setitem__(eid, {'id': v, 'at': now()}))
            elif kind == 'step' and val: got['said'] = True; self._step('step', val)
            elif kind == 'say': got['said'] = True; got['final'] = val; self._step('say', val)
            elif kind == 'final': got['final'] = val
        code, err, tail = run_once(a, argv, workdir(self.job), a.env(exe, self.job), log, on, lambda p: setattr(self, 'proc', p))
        final, said = got['final'], got['said']
        if code is None: return '出错', humane(eid, err), '', False
        if self.stopping: return '已停止', '你点了“停止”：没处理完的已退回“待提交”，改好可以再提交。', final, said
        if code != 0 or err: return '出错', humane(eid, err or '\n'.join(tail), code), final, said
        return '完成', '', final, said


class Live:
    """live 时（插话，2026-11-30）往 AI 的标准输入里送话。sent：送进去还没被它读到的；它读到一条回显一条（heard），
    一轮做完（turn_end）时都读到了就关上标准输入让它结束；还有没读到的就等它另起的那一轮。"""

    def __init__(self, adapter, first):
        self.a, self.first, self.p, self.lock, self.sent, self.closed = adapter, first, None, threading.Lock(), [], False

    def start(self, p):
        self.p = p
        if not self.say(self.first): self.close()

    def say(self, text):
        """送一句进去。送不进去（已经关了、进程没了）返回 False。"""
        with self.lock:
            if self.closed or not self.p or self.p.poll() is not None: return False
            try: self.p.stdin.write(self.a.user_line(text).encode('utf-8')); self.p.stdin.flush()
            except (OSError, ValueError): return False
            self.sent.append(text.strip()); return True

    def heard(self, text):
        with self.lock:
            t = text.strip()
            if t in self.sent: self.sent.remove(t)
            elif self.sent and not t: self.sent.pop(0)

    def turn_end(self):
        with self.lock:
            if not self.sent: self.close(locked=True)

    def close(self, locked=False):
        if not locked:
            with self.lock: return self.close(locked=True)
        if self.closed: return
        self.closed = True
        with contextlib.suppress(Exception): self.p and self.p.stdin and self.p.stdin.close()


def run_once(a, argv, cwd, env, log, on, keep=lambda p: None, live=None):
    """跑一次 AI 命令行（提交 AI 和对话框共用，2026-11-27）：逐条读它吐的 JSON 事件，翻成 (种类, 内容) 交给 on；原始输出记进 log（排查用）。
    keep(进程)：把进程交给调用方（“停止”要用）。live：Live（话从标准输入送，能插话）。返回 (返回码, 出错原话, 最后几行不是 JSON 的输出)；起不来时返回码是 None。
    读输出不死等（2026-11-30 用户：点停止后对话卡在“回复中”）：AI 自己结束了、它起的命令还占着输出通道时，等 2 秒就不读了。"""
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    err = ''; tail = []
    try:
        p = subprocess.Popen(argv, cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.PIPE if live else subprocess.DEVNULL, start_new_session=True, bufsize=0)
    except OSError as e:
        return None, str(e), []
    keep(p)
    if live: live.start(p)
    fd = p.stdout.fileno(); buf = b''; dead = None

    def handle(raw):
        nonlocal err, tail
        line = raw.decode('utf-8', 'replace'); lf.write(line + '\n'); line = line.strip()
        if not line: return
        try: ev = json.loads(line)
        except ValueError:
            tail = (tail + [line])[-5:]; return
        if not isinstance(ev, dict): return
        for kind, val in a.parse(ev):
            if kind == 'error': err = val
            elif kind == 'heard':
                if live: live.heard(val)
                on(kind, val)
            elif kind == 'turn_end':
                if live: live.turn_end()
            else: on(kind, val)
    with open(log, 'w', encoding='utf-8') as lf:
        while True:
            r, _, _ = select.select([fd], [], [], 0.5)
            if r:
                chunk = os.read(fd, 65536)
                if not chunk: break
                buf += chunk
                while b'\n' in buf:
                    raw, buf = buf.split(b'\n', 1); handle(raw)
                continue
            if p.poll() is not None:
                dead = dead or time.time()
                if time.time() - dead > 2: break
        if buf.strip(): handle(buf)
    if live: live.close()
    code = p.wait(); p.stdout.close()
    return code, err, tail


def descendants(pid):
    """一个进程下面的所有子孙进程（AI 跑命令时会另开进程组，只按进程组杀杀不干净）。"""
    try: out = subprocess.run(['ps', '-axo', 'pid=,ppid='], capture_output=True, text=True, timeout=5).stdout
    except Exception: return []
    kids = {}
    for ln in out.splitlines():
        with contextlib.suppress(ValueError):
            c, pp = map(int, ln.split()); kids.setdefault(pp, []).append(c)
    seen, todo = [], [pid]
    while todo:
        for c in kids.get(todo.pop(), []):
            if c not in seen: seen.append(c); todo.append(c)
    return seen


def kill(p):
    """结束 AI 进程，连同它起的所有子孙进程（2026-11-30：Claude 跑命令放在另一个进程组里，以前只杀 AI 自己那组，
    命令还占着输出通道，对话一直显示“回复中”）。不碰本服务自己的进程组。"""
    if not p or p.poll() is not None: return
    mine = os.getpgrp(); procs = [p.pid, *descendants(p.pid)]
    groups = set()
    for x in procs:
        with contextlib.suppress(Exception):
            g = os.getpgid(x)
            if g != mine: groups.add(g)

    def hit(sig):
        for g in groups:
            with contextlib.suppress(Exception): os.killpg(g, sig)
        for x in procs:
            with contextlib.suppress(Exception): os.kill(x, sig)
    hit(signal.SIGTERM)
    try: p.wait(5)
    except subprocess.TimeoutExpired: pass
    hit(signal.SIGKILL)
    with contextlib.suppress(Exception): p.wait(2)


def page_info(job, waiter=False, runner=None):
    """页面右上角和“AI 正在做什么”要的：当前引擎、状态（未装／未登录／在线／处理中／出错）、人话原因、最近一次处理的要点。"""
    eid = chosen(); st = engine_status(eid); rec = load(job); run = rec.get('run') or {}
    busy = bool(runner and runner.busy()) or (run.get('state') == '处理中' and not runner)
    if busy: state = '处理中'
    elif waiter: state = '在线'
    else: state = st['state']
    why = st['why'] if state in ('未装', '未登录') else ''
    if run.get('state') == '出错' and not busy and state == '在线': state, why = '出错', run.get('error') or ''
    if run.get('state') == '处理中' and runner and not runner.busy(): run = {**run, 'state': '已中断'}     # 服务重启过：上次没做完
    return {'engine': eid, 'name': st['name'], 'state': state, 'why': why, 'waiter': bool(waiter), 'online': bool(waiter or st['logged_in']),
            'run': {k: run.get(k) for k in ('n', 'engine', 'name', 'columns', 'items', 'state', 'started', 'ended', 'steps', 'summary', 'error', 'left')} if run else None}
