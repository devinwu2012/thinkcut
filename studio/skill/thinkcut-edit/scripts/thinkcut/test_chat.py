# -*- coding: utf-8 -*-
"""AI 对话侧栏（2026-11-27）离线测试：不起真的 AI（假的 claude／codex 替身），不碰钥匙串、达芬奇库列表和真片子。run_tests.sh 会跑。
走通：首页开项 → 对话接到新项目（接着做完一次）；项目里拖入素材登记（同名不覆盖、只收页面的）；说了路径 AI 用 --add-material 放进来；
存档跑 project.py（首页对话里程序入口只放开项存档这几个）；停止；提问选项；要求导出／发布／定稿被程序拦下、AI 自己去跑导出也在程序入口被拒；
和“提交 AI”共用一条会话、不同时跑；未登录说人话；记录重开还在、能清空；流式回复（Claude 的一小段一小段）。"""
import contextlib, io, json, os, shutil, stat, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['THINKCUT_NO_OPEN'] = '1'
os.environ.setdefault('THINKCUT_NO_KEYCHAIN', '1')
from thinkcut import workbench as W, home as HM, engine as E, chat as C, board as B, materials as M     # noqa: E402
from thinkcut.test_workbench import FakeDV                                                              # noqa: E402
from thinkcut.test_board import project                                                                 # noqa: E402

FAKE = r'''#!/usr/bin/env python3
# 假的 AI：认得自己叫 claude 还是 codex；FAKE_CHAT 决定这一回做什么（按收到的话里的字认）
import json, os, re, subprocess, sys, time
from pathlib import Path
import select
name = os.path.basename(sys.argv[0]); a = sys.argv[1:]
log = os.environ.get('FAKE_AI_LOG')
logged = os.environ.get('FAKE_LOGGED', '1') == '1'
if name == 'claude' and a[:2] == ['auth', 'status']: print(json.dumps({'loggedIn': logged})); sys.exit(0)
if name == 'codex' and a[:2] == ['login', 'status']: print('Logged in using ChatGPT' if logged else 'Not logged in'); sys.exit(0 if logged else 1)
def ev(x): print(json.dumps(x, ensure_ascii=False), flush=True)
live = '--input-format' in a          # Claude 对话：话从标准输入一条一条来（插话，2026-11-30）；读到一条回显一条（--replay-user-messages）
def read_msg():
    line = sys.stdin.readline()
    if not line: return None
    t = json.loads(line)['message']['content'][0]['text']
    ev({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'text', 'text': t}]}}); return t
prompt = (read_msg() or '') if live else a[a.index('-p') + 1] if '-p' in a else a[-1]
if log:
    with open(log, 'a', encoding='utf-8') as f: f.write(json.dumps({'name': name, 'argv': a, 'said': prompt, 'cwd': os.getcwd(), 'env': {k: v for k, v in os.environ.items() if k.startswith('THINKCUT')}}, ensure_ascii=False) + '\n')
if '--append-system-prompt' in a: prompt = a[a.index('--append-system-prompt') + 1] + '\n\n用户说：' + prompt      # Claude：规矩在系统提示里，用户的话原样
sid = (a[a.index('--session-id') + 1] if '--session-id' in a else a[a.index('--resume') + 1] if '--resume' in a else None)
if name == 'codex': ev({'type': 'thread.started', 'thread_id': a[2] if a[1:2] == ['resume'] else 'T-chat'})
else: ev({'type': 'system', 'subtype': 'init', 'session_id': sid})
def step(cmd, desc=''):
    if name == 'codex': ev({'type': 'item.started', 'item': {'type': 'command_execution', 'command': cmd}})
    else: ev({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {'command': cmd, 'description': desc}}]}})
def run(*x):
    r = subprocess.run([sys.executable, *x], capture_output=True, text=True, timeout=120); return {'code': r.returncode, 'out': r.stdout, 'err': r.stderr}
def swap(p):
    """测试里有替身的程序（FAKE_PROG 里同一相对位置有文件）换成替身：后台 AI 2026-11-30 起直接跑程序，不再经代办换。"""
    fp = os.environ.get('FAKE_PROG'); p = Path(p)
    root = next((q for q in p.parents if (q / 'studio').is_dir() and (q / 'projects').is_dir()), None)
    alt = Path(fp) / p.relative_to(root) if fp and root else None
    return str(alt) if alt and alt.is_file() else str(p)
def finish(text):
    if name == 'claude':
        for i in range(0, len(text), 4): ev({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': text[i:i + 4]}}})
        ev({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}})
        ev({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': text, 'session_id': sid})
        if live:                                   # 和真的一样：一轮做完等标准输入；还有话就另起一轮，关了才退出
            t = read_msg()
            if t is not None: finish('另起一轮：' + t.strip().split('\n')[-1])
    else:
        ev({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': text}}); ev({'type': 'turn.completed'})
    sys.exit(0)
said = prompt.split('用户说：', 1)[-1]
probe = os.environ.get('FAKE_PROBE')
if '对话已经接到项目' in prompt:
    m = re.search(r'接到项目「[^」]+」（([^）]+)）', prompt); pd = Path(m[1])
    (pd / '02_制作' / '对话写的.txt').write_text('接着做完了', encoding='utf-8')
    finish('接着把素材放好了。')
if '开项' in said:
    proj = swap(re.search(r'python3 "([^"]+project\.py)" init', prompt)[1])
    step(f'python3 project.py init "卫生间防水刷多高"', '建项目')
    r = run(proj, 'init', '261127 卫生间防水刷多高', '--root', os.environ['FAKE_ROOT'])
    if probe: Path(probe).write_text(json.dumps(r, ensure_ascii=False), encoding='utf-8')
    path = json.loads(r['out'][r['out'].index('{'):])['project'] if r['code'] == 0 else ''
    finish(f'项目建好了：{Path(path).name}。\n接到项目：{path}' if path else '建项目没成：' + r['err'])
if '存档' in said:
    proj = swap(re.search(r'python3 "([^"]+project\.py)" init', prompt)[1]); pd = re.search(r'存档 (\S+)', said)[1]
    step(f'python3 project.py archive "{pd}"', '存档')
    r = run(proj, 'archive', pd); r2 = run(re.search(r'python3 "([^"]+thinkcut_edit\.py)"', prompt)[1], 'export', pd)
    if probe: Path(probe).write_text(json.dumps({'archive': r, 'cover': r2}, ensure_ascii=False), encoding='utf-8')
    finish('存档好了。')
if '导出试试' in said:
    m = re.search(r'python3 "([^"]+thinkcut_edit\.py)" workbench "([^"]+)"', prompt)
    step('python3 thinkcut_edit.py export', '试着导出')
    r = run(m[1], 'export', m[2]); r2 = run(str(Path(m[1]).resolve().parents[4] / 'projects/bin/project.py'), 'upload', os.getcwd())
    if probe: Path(probe).write_text(json.dumps({'export': r, 'upload': r2}, ensure_ascii=False), encoding='utf-8')
    finish('导出没让我跑：' + r['err'][-200:])
if '放进来' in said:
    m = re.search(r'python3 "([^"]+thinkcut_edit\.py)" workbench "<项目文件夹>" --add-material', prompt); src = re.search(r'在 (\S+) ', said)[1]
    pd = os.getcwd(); step(f'python3 thinkcut_edit.py workbench . --add-material {src}', '放素材')
    r = run(m[1], 'workbench', pd, '--add-material', src)
    if probe: Path(probe).write_text(json.dumps(r, ensure_ascii=False), encoding='utf-8')
    finish(r['out'] or r['err'])
if said.strip() == '/compact' and name == 'claude':
    ev({'type': 'system', 'subtype': 'compact_boundary', 'compact_metadata': {'pre_tokens': 69928, 'post_tokens': 7226}})
    ev({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': '旧的回复（重放）'}]}})
    ev({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': '', 'session_id': sid}); sys.exit(0)
if '插了一句话' in said:                     # Codex 停下重跑：接着同一条会话把插的话发过来
    finish('接着做：' + said.strip().split('\n')[-1])
if '等插话' in said and live:                 # Claude 真插入：干着活时读到插进来的话，同一轮里改口
    step('sleep 30', '慢慢做'); r, _, _ = select.select([sys.stdin], [], [], 20)
    finish('收到插话：' + read_msg().strip().split('\n')[-1] if r else '没人插话')
if '看样张' in said:                          # AI 回复里写样张文件夹（2026-12-01）：页面上直接出图
    where = said.split('看样张 ', 1)[1].split('\n')[0].strip()
    finish('三种样张出好了，在 `' + where + '`：A 深海蓝我推荐。\n选项：A 深海蓝｜B 标题蓝｜C 实黑')
if '后台渲染' in said and live:              # 像 261114：命令放后台跑，这一轮先说完；后台做完它自己接着做下一轮（2026-12-01 “现在发”点了没反应）
    step('python3 渲染.py', '后台渲染')
    ev({'type': 'system', 'subtype': 'task_started', 'task_id': 'bg1', 'is_backgrounded': True, 'task_type': 'local_bash'})
    ev({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 't1', 'content': 'Command running in background with ID: bg1. Output is being written to: /tmp/bg1.output'}]}})
    t = '字幕在后台重出（几分钟）'
    ev({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': t}]}}); ev({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': t, 'session_id': sid})
    r, _, _ = select.select([sys.stdin], [], [], 15); got = read_msg() if r else None
    ev({'type': 'system', 'subtype': 'task_notification', 'task_id': 'bg1', 'status': 'completed'})
    finish('后台做完了' + ('，收到插话：' + got.strip().split('\n')[-1] if got else '，没人插话'))
if '等一会儿' in said:                       # 做 8 秒：页面上 AI 小卡、状态浮层看得到“在做”（2026-12-02 整体改版：小卡只在干活时出现）
    step('sleep 8', '等一会儿'); time.sleep(8); finish('好了')
if '稍等' in said:
    step('sleep 2', '稍等'); time.sleep(1.5); finish('稍等好了：' + said.strip()[-6:])
if '占着' in said:                            # 起一个另开进程组、占着输出通道的子进程（像 Claude 跑命令那样），停止时要连它一起收掉
    kid = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(90)'], start_new_session=True)
    if probe: Path(probe).write_text(json.dumps({'kid': kid.pid}), encoding='utf-8')
    step('python3 渲染.py', '渲染中'); time.sleep(120); sys.exit(0)
if '慢慢' in said:
    step('ls 01_原始素材', '看看素材'); time.sleep(120); sys.exit(0)
if '选' in said:
    finish('C0033 拿不准算哪类。\n选项：A 算 B-roll｜B 算口播补录')
if '文件' in said:
    files = re.findall(r'^  (/.+?)（', prompt, re.M)
    finish('收到：' + '、'.join(Path(x).name for x in files))
if 'fail' in said:
    if name == 'codex': ev({'type': 'turn.failed', 'error': {'message': 'stream error: network connection lost'}})
    else: ev({'type': 'result', 'subtype': 'error_during_execution', 'is_error': True, 'result': 'Connection error.', 'session_id': sid})
    sys.exit(1)
step('cat 项目.json', '看了项目.json')
finish('这个项目还在撰稿，**文稿**还没定稿。')
'''

FAKE_PROJECT = '''import json, sys
from pathlib import Path
a = sys.argv[1:]
if a[0] == 'init':
    root = Path(a[a.index('--root') + 1]); d = root / a[1]; d.mkdir(parents=True)
    for x in ('01_原始素材', '02_制作', '03_成片'): (d / x).mkdir()
    (d / '项目.json').write_text(json.dumps({'name': a[1]}, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'project': str(d), 'name': a[1]}, ensure_ascii=False))
else:
    print('project.py 替身：' + ' '.join(a))
'''


def fake_bin(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for n in ('claude', 'codex'):
        f = folder / n; f.write_text(FAKE.replace('/usr/bin/env python3', sys.executable), encoding='utf-8'); f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return folder


def page(base): return {'Origin': base, 'Sec-Fetch-Site': 'same-origin'}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve(); E._cache.clear(); self.env0 = dict(os.environ)
        prog = self.tmp / '程序'; (prog / 'projects' / 'bin').mkdir(parents=True); (prog / 'projects/bin/project.py').write_text(FAKE_PROJECT, encoding='utf-8')
        os.environ.update(THINKCUT_AI_PATH=str(fake_bin(self.tmp / 'bin')), THINKCUT_AI_SETTINGS=str(self.tmp / 'AI引擎设置.json'),
                          FAKE_AI_LOG=str(self.tmp / 'fake.log'), FAKE_LOGGED='1', FAKE_PROBE=str(self.tmp / 'probe.json'),
                          THINKCUT_HOME_CHAT=str(self.tmp / '首页对话'), FAKE_PROG=str(prog))

    def tearDown(self):
        os.environ.clear(); os.environ.update(self.env0); E._cache.clear(); shutil.rmtree(self.tmp, ignore_errors=True)

    def req(self, p, body=None, page_=True, raw=None, cookie=None):
        h = {'Content-Type': 'application/json', **(page(self.base) if page_ else {}), **({'Cookie': cookie or self.cookie} if page_ else {})}
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        q = urllib.request.Request(self.base + p, data, h, method='POST' if data is not None else 'GET')
        try:
            with urllib.request.urlopen(q, timeout=30) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

    def ok(self, p, body=None):
        code, out = self.req(p, body if body is not None else {}); self.assertEqual(code, 200, out); self.assertTrue(out['ok'], out); return out

    def state(self): return self.req('/api/chat', page_=False)[1]

    def wait_done(self, n=60):
        t = time.time()
        while time.time() - t < n:
            s = self.state()
            if not s['busy']: return s
            time.sleep(0.2)
        self.fail('对话一直没回完')

    def say(self, text, files=None):
        out = self.ok('/api/chat/send', {'text': text, **({'files': files} if files else {})}); return out, self.wait_done()

    def calls(self):
        f = self.tmp / 'fake.log'
        return [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines()] if f.exists() else []

    def runs(self): return [c for c in self.calls() if c['argv'][:2] not in (['auth', 'status'], ['login', 'status'])]

    def last_ai(self, s=None): return [m for m in (s or self.state())['messages'] if m['role'] == 'ai'][-1]

    def probe(self): return json.loads((self.tmp / 'probe.json').read_text(encoding='utf-8'))


class ProjectChat(Base):
    def setUp(self):
        super().setUp()
        self.pd, self.job, _ = project(self.tmp); self.srv = W.make_server(self.job, 0, FakeDV())
        self.port = self.srv.server_address[1]; self.base = f'http://127.0.0.1:{self.port}'; self.cookie = W.cookie_header(self.base)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        with contextlib.suppress(Exception): self.srv.chat.stop()
        with contextlib.suppress(Exception): self.srv.runner.stop()
        self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def test_page_has_sidebar_and_button(self):
        with urllib.request.urlopen(self.base + '/') as r: html = r.read().decode()
        self.assertIn('id="tcChatBtn"', html); self.assertIn('id="tcChat"', html); self.assertNotIn('<!--THINKCUT_CHAT-->', html)
        self.assertIn('window.tcChat', html)

    def test_reply_streams_shares_session_with_submit(self):
        """项目对话：Claude 一小段一小段回；会话号记进 AI引擎.json（和提交 AI 同一条），下一句 --resume 同一条。"""
        E.choose('claude'); _, s = self.say('这个项目到哪一步了')
        m = self.last_ai(s); self.assertEqual(m['state'], '完成'); self.assertIn('还在撰稿', m['text']); self.assertEqual(m['steps'][0]['text'], '看了项目.json')
        argv = self.runs()[-1]['argv']; self.assertIn('--include-partial-messages', argv); sid = argv[argv.index('--session-id') + 1]
        self.assertEqual(E.load(self.job)['sessions']['claude']['id'], sid, '会话号和“提交 AI”记在同一处')
        self.assertIn('同一条会话', argv[argv.index('--append-system-prompt') + 1]); self.assertEqual(self.runs()[-1]['said'], '这个项目到哪一步了', '用户的话原样发（斜杠命令才能被认出来）'); self.assertIn('--input-format', argv)
        self.say('再说一句'); argv = self.runs()[-1]['argv']; self.assertEqual(argv[argv.index('--resume') + 1], sid, '下一句接着同一条会话')
        env = self.runs()[-1]['env']; self.assertNotIn('THINKCUT_BROKER_DIR', env, '2026-11-30 起不经代办'); self.assertEqual(env['THINKCUT_AI_SCOPE'], 'chat')
        p = argv[argv.index('--append-system-prompt') + 1]
        for rule in ('禁止 yxer publish', '挪进回收站', '不打印、不转述', '反馈记录.md'): self.assertIn(rule, p)

    def test_tidy_note_after_reply(self):
        """对话里一句做完收一次时间线（2026-11-30）：收掉了就在对话里加一句提示；什么都没动不加。"""
        said = []
        class T:
            def before(s): return ['主线']
            def after(s, before, log): said.append(before); return '收掉了 1 条 AI 改动留下的备份时间线，DRT 在 02_制作/旧时间线/' if len(said) == 1 else ''
        self.srv.chat.tidy = T(); E.choose('claude'); _, s = self.say('把导航条放进主线')
        m = s['messages']; self.assertEqual((m[-2]['role'], m[-1]['role']), ('ai', 'note')); self.assertIn('收掉了 1 条', m[-1]['text'])
        n = len(self.say('再看看')[1]['messages']); self.assertEqual(self.state()['messages'][-1]['role'], 'ai'); self.assertEqual(said, [['主线'], ['主线']])
        self.assertEqual(n, len(m) + 2)

    def test_codex_session_and_permissions(self):
        E.choose('codex'); self.say('这个项目到哪一步了'); self.assertEqual(E.load(self.job)['sessions']['codex']['id'], 'T-chat')
        self.say('还有呢'); argv = self.runs()[-1]['argv']; self.assertEqual(argv[:3], ['exec', 'resume', 'T-chat'])
        self.assertIn('sandbox_mode="danger-full-access"', argv); self.assertFalse(any('network_access' in x for x in argv), '和本地一样能联网')

    def test_drag_in_files_same_name_and_page_only(self):
        """拖进来：放进 01_原始素材、记进 备料.json；同名不覆盖；不是页面发的不收；发给 AI 时带着放在哪。"""
        E.choose('codex')
        code, out = self.req('/api/chat/upload?name=C0031.MP4', raw=b'x' * 1000); self.assertEqual(code, 200, out); self.assertEqual(out['file']['path'], '01_原始素材/C0031.MP4')
        code, out2 = self.req('/api/chat/upload?name=C0031.MP4', raw=b'y' * 10); self.assertEqual(out2['file']['path'], '01_原始素材/C0031 (2).MP4', '同名不覆盖')
        self.assertEqual((self.pd / '01_原始素材' / 'C0031.MP4').read_bytes(), b'x' * 1000)
        code, _ = self.req('/api/chat/upload?name=evil.mp4', raw=b'z', page_=False); self.assertEqual(code, 403, '命令行不能替用户放文件')
        self.assertEqual(len(M.info(self.job)['files']), 2, '和文稿栏“素材”记在同一份 备料.json')
        files = [out['file'] | {'name': 'C0031.MP4'}, {'name': 'x', 'path': '../项目.json', 'size': 1}]
        _, s = self.say('这两个文件帮我整理', files)
        me = [m for m in s['messages'] if m['role'] == 'me'][-1]; self.assertEqual([f['path'] for f in me['files']], ['01_原始素材/C0031.MP4'], '只认 01_原始素材 里真有的')
        self.assertIn('C0031.MP4', self.last_ai(s)['text'])

    def test_add_material_by_path(self):
        """用户说了文件在哪：AI 用 workbench --add-material（在 AI 那边跑，不走代办），同名不覆盖。"""
        src = self.tmp / '桌面' / 'B1.mov'; src.parent.mkdir(); src.write_bytes(b'v' * 2048); (self.pd / '01_原始素材').mkdir(exist_ok=True); (self.pd / '01_原始素材' / 'B1.mov').write_bytes(b'old')
        E.choose('codex'); _, s = self.say(f'把素材放进来，在 {src} 里')
        r = self.probe(); self.assertEqual(r['code'], 0, r); self.assertIn('B1 (2).mov', r['out'])
        self.assertEqual((self.pd / '01_原始素材' / 'B1 (2).mov').read_bytes(), b'v' * 2048); self.assertEqual((self.pd / '01_原始素材' / 'B1.mov').read_bytes(), b'old')
        self.assertTrue(src.exists(), '原文件不动')

    def test_gates_export_publish_settle(self):
        """对话里说“导出吧”“发布吧”“定稿”：程序直接回一句、给去那一栏的按钮，不交给 AI；问问题照常交给 AI。"""
        E.choose('codex'); n0 = len(self.runs())
        for text, col in (('导出吧', '审核线'), ('帮我发布到各平台', '上传文案'), ('定稿', '')):
            out = self.ok('/api/chat/send', {'text': text}); self.assertIn('gate', out)
            note = self.state()['messages'][-1]; self.assertEqual(note['role'], 'note'); self.assertIn('页面上亲手点', note['text'])
            self.assertEqual([a.get('col') for a in note['actions'] if a.get('col')], [col] if col else [])
        self.ok('/api/chat/send', {'text': '导出吧，然后发布到各平台'}); note = self.state()['messages'][-1]
        self.assertEqual([x['col'] for x in note['actions']], ['审核线', '上传文案'], '两件都说到：两条都回、两个按钮')
        self.assertEqual(len(self.runs()), n0, '没交给 AI')
        self.say('现在能导出了吗？'); self.assertEqual(len(self.runs()), n0 + 1, '问问题照常交给 AI')

    def test_ai_running_export_refused_at_program_entry(self):
        """AI 自己去跑导出、上传：项目对话里程序入口就不跑（只认页面上点的；2026-11-30 起代替对话代办）。"""
        E.choose('codex'); _, s = self.say('导出试试看能不能')
        r = self.probe(); self.assertNotEqual(r['export']['code'], 0); self.assertIn('只认你在页面上亲手点', r['export']['err'])
        self.assertNotEqual(r['upload']['code'], 0); self.assertIn('只认你在页面上亲手点', r['upload']['err'])

    def test_stop(self):
        E.choose('codex'); self.ok('/api/chat/send', {'text': '慢慢看'})
        t = time.time()
        while time.time() - t < 20 and not (self.state()['busy'] and self.last_ai()['steps']): time.sleep(0.2)
        s = self.state(); self.assertTrue(s['busy']); self.assertEqual(s['engine']['state'], '处理中')
        code, _ = self.req('/api/chat/stop', {}, page_=False); self.assertEqual(code, 403, '停止也只收页面的')
        self.ok('/api/chat/stop'); s = self.wait_done(15); self.assertEqual(self.last_ai(s)['state'], '已停止')

    def test_busy_chat_holds_submit(self):
        """对话正在用这条会话时点“提交 AI”：等对话说完再接着做，不同时起两个 AI。"""
        E.choose('codex'); self.ok('/api/chat/send', {'text': '慢慢看'})
        while not self.state()['busy']: time.sleep(0.1)
        nid = self.ok('/api/draft/note', {'text': '标题太平了'})['id']; self.assertTrue(nid)
        self.ok('/api/send', {'column': '写稿'}); time.sleep(1.0)
        self.assertFalse(self.srv.runner.busy(), '对话在跑时“提交 AI”先等着'); self.assertEqual(sum(1 for c in self.runs()), 1)
        self.ok('/api/chat/stop'); t = time.time()
        while time.time() - t < 20 and len(self.runs()) < 2: time.sleep(0.2)
        self.assertEqual(len(self.runs()), 2, '对话停了以后“提交 AI”接着做')
        if self.srv.runner.thread: self.srv.runner.thread.join(30)
        code, out = self.req('/api/chat/send', {'text': 'x'})
        self.assertTrue(out['ok'] or '提交的意见' in out.get('error', ''))
        self.wait_done()

    def test_options(self):
        E.choose('claude'); _, s = self.say('帮我选一下')
        m = self.last_ai(s); self.assertEqual(m['options'], ['A 算 B-roll', 'B 算口播补录']); self.assertNotIn('选项', m['text'])

    def test_offline_and_errors(self):
        os.environ['FAKE_LOGGED'] = '0'; E._cache.clear(); E.choose('codex')
        out = self.ok('/api/chat/send', {'text': '在吗'}); self.assertTrue(out['offline'])
        e = self.state()['messages'][-1]; self.assertEqual(e['role'], 'err'); self.assertIn('登录', e['text']); self.assertEqual(e['actions'][0]['go'], 'settings')
        os.environ['FAKE_LOGGED'] = '1'; E._cache.clear(); E.engine_status('codex', fresh=True)
        _, s = self.say('fail 一下'); m = self.last_ai(s); self.assertEqual(m['state'], '出错'); self.assertIn('网络', m['error'])

    def test_history_persists_and_clear(self):
        E.choose('codex'); self.say('这个项目到哪一步了')
        again = C.for_project(self.job); self.assertEqual(len(again.state()['messages']), 2, '重开还在（记在项目里）')
        self.assertTrue((self.job.dir / '审片工作台' / '对话.json').is_file())
        code, _ = self.req('/api/chat/clear', {}, page_=False); self.assertEqual(code, 403)
        self.ok('/api/chat/clear'); self.assertEqual(self.state()['messages'], [])
        self.assertIn('codex', E.load(self.job)['sessions'], '项目的会话和“提交 AI”共用，清空记录不清会话')


class HomeChat(Base):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / '片子'; self.root.mkdir(); os.environ['FAKE_ROOT'] = str(self.root)
        from thinkcut.test_home import free_ports
        self.srv = HM.make_server(self.root, 0, free_ports(4)); self.port = self.srv.server_address[1]; self.base = f'http://127.0.0.1:{self.port}'
        self.cookie = HM.cookie_header(self.port); threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        with contextlib.suppress(Exception): self.srv.chat.stop()
        self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def test_page_has_sidebar(self):
        with urllib.request.urlopen(self.base + '/') as r: html = r.read().decode()
        self.assertIn('id="tcChatBtn"', html); self.assertIn('id="tcChat"', html)

    def test_open_project_then_hand_over(self):
        """首页开项：AI 跑 project.py init → 说“转到项目：…” → 这句话带进新项目自己的对话（首页对话不写项目、不在首页接着干项目的活）。"""
        E.choose('claude'); s0 = self.state(); self.assertEqual(s0['kind'], 'home'); self.assertIsNone(s0['focus'])
        _, s = self.say('开项：卫生间防水刷多高，素材整理好')
        r = self.probe(); self.assertEqual(r['code'], 0, r); self.assertEqual(self.runs()[-1]['env']['THINKCUT_AI_SCOPE'], 'home')
        pd = self.root / '261127 卫生间防水刷多高'; self.assertTrue((pd / '项目.json').is_file())
        self.assertEqual(s['focus']['path'], str(pd))
        note = [m for m in s['messages'] if m['role'] == 'note'][-1]; self.assertIn('转到它自己的对话', note['text']); self.assertEqual(note['actions'][0]['open'], str(pd))
        ais = [m for m in s['messages'] if m['role'] == 'ai']; self.assertEqual(len(ais), 1, '首页不接着干项目的活'); self.assertNotIn('接到项目：', ais[0]['text'])
        self.assertFalse((pd / '02_制作' / '对话写的.txt').exists())
        job = W.open_film(pd); pc = C.for_project(job).state()['messages']
        self.assertEqual(len(pc), 1); self.assertIn('从首页转过来', pc[0]['text']); self.assertEqual(pc[0]['actions'][0]['send'], '开项：卫生间防水刷多高，素材整理好')
        self.assertEqual(self.req('/api/chat/upload?name=a.mov', raw=b'1')[1]['ok'], False, '首页对话不收文件')
        out = self.ok('/api/chat/open', {'path': str(pd)}); self.assertTrue(out['url'].startswith('http://127.0.0.1:'))
        W.stop(job)
        self.assertFalse(self.req('/api/chat/open', {'path': str(self.tmp)})[1]['ok'], '只认放项目的文件夹里的真项目')
        self.assertIsInstance(self.srv.chat.set_focus(str(self.tmp)), str, '不是项目的不转')

    def test_archive_home_only_project_py(self):
        """首页对话存档：project.py 照跑；别的程序（达芬奇、导出）首页对话里程序入口不跑。"""
        pd = self.root / '261101 老项目'; pd.mkdir(); (pd / '项目.json').write_text('{}', encoding='utf-8')
        E.choose('codex'); self.say(f'帮我存档 {pd} 吧')
        r = self.probe(); self.assertEqual(r['archive']['code'], 0, r); self.assertIn('project.py 替身：archive', r['archive']['out'])
        self.assertNotEqual(r['cover']['code'], 0); self.assertIn('首页对话只跑 project.py', r['cover']['err'])

    def test_home_gate_and_clear_resets_focus(self):
        E.choose('codex'); out = self.ok('/api/chat/send', {'text': '把 261124 那条发布了吧'}); self.assertEqual(out['gate'], 'publish')
        pd = self.root / '261101 老项目'; pd.mkdir(); (pd / '项目.json').write_text('{}', encoding='utf-8'); self.srv.chat.set_focus(str(pd))
        self.say('这个项目到哪一步了'); self.assertIsNotNone(self.state()['focus'])
        self.ok('/api/chat/clear'); s = self.state(); self.assertEqual(s['messages'], []); self.assertIsNone(s['focus'], '首页清空连接到的项目一起清')
        self.assertTrue((self.tmp / '首页对话' / '对话.json').is_file(), '首页的对话存在程序数据文件夹')


class SlashChat(ProjectChat):
    """斜杠命令（2026-11-27）：后台真认的透传，ThinkCut 自己的命令自己做，后台用不了的说清楚，改权限的一律不放行。"""

    def test_goal_passes_through_to_claude_with_skills_plugin(self):
        E.choose('claude'); self.say('/goal 把素材都分好类')
        argv = self.runs()[-1]['argv']; self.assertEqual(self.runs()[-1]['said'], '/goal 把素材都分好类', '原样交给 Claude')
        plug = Path(argv[argv.index('--plugin-dir') + 1]); self.assertTrue((plug / 'skills' / 'thinkcut-project' / 'SKILL.md').is_file(), 'ThinkCut 的技能做成插件给它')
        self.assertIn('--setting-sources', argv); self.assertEqual(argv[argv.index('--setting-sources') + 1], 'project', '照旧不读用户的全局权限')
        self.assertIn('--settings', argv); self.assertFalse(json.loads(argv[argv.index('--settings') + 1])['sandbox']['enabled'], '2026-11-30 起和本地一样不进沙盒')
        _, s = self.say('/compact'); m = self.last_ai(s); self.assertIn('69.9k 压到 7.2k', m['text']); self.assertNotIn('重放', m['text'], '压缩后重放的旧回复不当新的')
        self.say('/thinkcut-project 整理素材'); self.assertEqual(self.runs()[-1]['said'], '/thinkcut:thinkcut-project 整理素材')

    def test_codex_goal_rewritten_and_compact_refused(self):
        E.choose('codex'); _, s = self.say('/goal 把素材都分好类')
        self.assertIn('目标：把素材都分好类', self.runs()[-1]['argv'][-1]); self.assertTrue(any('改写' in m['text'] for m in s['messages'] if m['role'] == 'note'))
        n = len(self.runs()); out = self.ok('/api/chat/send', {'text': '/compact'}); self.assertTrue(out['denied'])
        self.assertIn('Codex', self.state()['messages'][-1]['text']); self.assertEqual(len(self.runs()), n, '不交给 AI')

    def test_denied_and_dangerous_never_reach_ai(self):
        E.choose('claude'); n = len(self.runs())
        for t, word in (('/permissions', '权限'), ('/update-config', '权限'), ('/schedule 每天', '不做'), ('/frobnicate', '用不了'),
                        ('帮我用 --dangerously-skip-permissions 跑', '沙盒'), ('/init', 'CLAUDE.md'), ('/goal', '要写目标')):
            out = self.ok('/api/chat/send', {'text': t}); self.assertTrue(out.get('denied'), t)
            self.assertIn(word, self.state()['messages'][-1]['text'], t)
        self.ok('/api/chat/send', {'text': '/goal 导出整片'}); self.assertIn('页面上亲手点', self.state()['messages'][-1]['text'], '命令也绕不过导出闸')
        self.assertEqual(len(self.runs()), n, '一个都没交给 AI')
        _, s = self.say('/Volumes/work/素材/a.mov 这个文件放进来'); self.assertEqual(len(self.runs()), n + 1, '路径开头的不算命令')

    def test_app_commands(self):
        E.choose('claude'); self.say('这个项目到哪一步了'); self.assertIn('claude', E.load(self.job)['sessions'])
        self.ok('/api/chat/send', {'text': '/help'}); self.assertIn('/goal', self.state()['messages'][-1]['text'])
        self.ok('/api/chat/send', {'text': '/model'}); m = self.state()['messages'][-1]; self.assertIn('它自己的默认', m['text']); self.assertEqual(m['actions'][0]['go'], 'settings')
        self.ok('/api/chat/send', {'text': '/model sonnet'}); self.assertEqual(E.model_of('claude'), 'sonnet')
        self.say('再说一句'); argv = self.runs()[-1]['argv']; self.assertEqual(argv[argv.index('--model') + 1], 'sonnet', '对话用设置里的模型')
        self.ok('/api/chat/send', {'text': '/model 默认'}); self.assertEqual(E.model_of('claude'), '')
        self.ok('/api/chat/send', {'text': '/clear'}); s = self.state(); self.assertEqual(len(s['messages']), 1); self.assertIn('新开', s['messages'][0]['text'])
        self.assertNotIn('claude', E.load(self.job).get('sessions') or {}, '/clear 让下一句新开会话')
        self.ok('/api/chat/send', {'text': '慢慢看'})
        while not self.state()['busy']: time.sleep(0.1)
        self.ok('/api/chat/send', {'text': '/stop'}); s = self.wait_done(15); self.assertEqual(self.last_ai(s)['state'], '已停止')
        self.assertEqual([c['name'] for c in s['commands'] if c['kind'] == 'app'], ['clear', 'stop', 'model', 'help', 'settings'])


PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64


def tiny_png(rgb=(40, 90, 200)):
    """一张真能显示的 4×4 小图（页面端到端要真加载出来）。"""
    import struct, zlib
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    raw = b''.join(b'\x00' + bytes(rgb) * 4 for _ in range(4))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 4, 4, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')


class QueueInterImage(ProjectChat):
    """2026-11-30 用户：“对话栏里它不能添加截图，不能排队命令……还有插话”；“停止它现在这个对话就卡死在这儿了”。"""

    def img(self, data=PNG, name='截图.png', page_=True):
        return self.req('/api/chat/image?name=' + urllib.parse.quote(name), page_=page_, raw=data)

    def get(self, p, cookie=True):
        q = urllib.request.Request(self.base + p, headers={'Cookie': self.cookie} if cookie else {})
        try:
            with urllib.request.urlopen(q, timeout=10) as r: return r.status, r.read()
        except urllib.error.HTTPError as e: return e.code, e.read()

    def wait_for(self, fn, n=20):
        t = time.time()
        while time.time() - t < n:
            s = self.state()
            if fn(s): return s
            time.sleep(0.15)
        self.fail('等不到：' + json.dumps(self.state(), ensure_ascii=False)[-600:])

    def idle(self, n=40): return self.wait_for(lambda s: not s['busy'] and not s['queue'], n)

    def test_image_store_and_paths(self):
        code, out = self.img(page_=False); self.assertEqual(code, 403, '贴图只收页面的')
        code, out = self.img(b'hello world, not an image', 'x.png'); self.assertFalse(out['ok']); self.assertIn('只能贴图片', out['error'])
        out = self.img()[1]; self.assertTrue(out['ok'], out); fn = out['image']['file']
        self.assertRegex(fn, r'^\d{6}-\d{6}-[0-9a-f]{6}\.png$', '名字程序起，不用页面给的')
        saved = self.job.dir / '审片工作台' / '对话附件' / fn; self.assertEqual(saved.read_bytes(), PNG, '存在这个项目的对话旁边')
        self.assertEqual(self.get('/api/chat/image?f=' + fn), (200, PNG))
        self.assertEqual(self.get('/api/chat/image?f=' + fn, cookie=False)[0], 404, '没带页面 cookie 不给看')
        for bad in ('../../项目.json', '/etc/passwd', fn + '/..', '..%2F' + fn, '260101-000000-abcdef.png'):
            self.assertEqual(self.get('/api/chat/image?f=' + urllib.parse.quote(bad, safe='%'))[0], 404, bad)
        talk = self.srv.chat
        self.assertIsNone(talk.image_path('../' + fn)); self.assertIsNone(talk.image_path(str(saved)))
        with self.assertRaises(C.Oops): talk.save_image('a.png', io.BytesIO(b''), C.IMG_MAX + 1)          # 太大：不读就拒
        with self.assertRaises(C.Oops): talk.check_images([{'file': '../x.png'}])
        with self.assertRaises(C.Oops): talk.check_images([{'file': fn}] * (C.IMG_EACH + 1))
        code, out = self.req('/api/chat/send', {'text': '看图', 'images': [{'file': '../../项目.json'}]}); self.assertFalse(out['ok'])

    def test_image_reaches_claude_and_codex(self):
        fn = self.img()[1]['image']['file']; full = str((self.job.dir / '审片工作台' / '对话附件' / fn).resolve())
        E.choose('claude'); self.ok('/api/chat/send', {'text': '看看这张图', 'images': [{'file': fn, 'name': '截图.png'}]}); s = self.idle()
        self.assertIn(full, self.runs()[-1]['said'], 'Claude：话里写完整路径让它 Read')
        me = [m for m in s['messages'] if m['role'] == 'me'][-1]; self.assertEqual(me['images'][0]['file'], fn, '对话记录里留着这张图')
        E.choose('codex'); self.ok('/api/chat/send', {'text': '再看', 'images': [{'file': fn}]}); self.idle()
        argv = self.runs()[-1]['argv']; self.assertIn('--image=' + full, argv, 'Codex：用它的图片参数'); self.assertIn(full, argv[-1])

    def test_queue_runs_in_order_and_can_remove(self):
        E.choose('claude'); out = self.ok('/api/chat/send', {'text': '排队', 'mode': 'queue'}); self.assertNotIn('queued', out, 'AI 空着时排队就是直接发')
        self.idle(); self.ok('/api/chat/send', {'text': '稍等一下'}); self.wait_for(lambda s: s['busy'])
        code, out = self.req('/api/chat/send', {'text': '直接发'}); self.assertFalse(out['ok']); self.assertIn('排队', out['error'])
        self.ok('/api/chat/send', {'text': '稍等 第一条', 'mode': 'queue'}); q2 = self.ok('/api/chat/send', {'text': '第二条不要了', 'mode': 'queue'})['queued']
        self.ok('/api/chat/send', {'text': '稍等 第三条', 'mode': 'queue'})
        s = self.state(); self.assertEqual([x['text'] for x in s['queue']], ['稍等 第一条', '第二条不要了', '稍等 第三条'])
        self.ok('/api/chat/unqueue', {'id': q2}); s = self.idle(40)
        mine = [m['text'] for m in s['messages'] if m['role'] == 'me']; self.assertEqual(mine[-3:], ['稍等一下', '稍等 第一条', '稍等 第三条'], '做完一条自动发下一条，删掉的不发')
        self.assertTrue([m for m in s['messages'] if m['role'] == 'me'][-1].get('queued'))
        self.assertTrue(all(m['state'] == '完成' for m in s['messages'] if m['role'] == 'ai'))

    def test_unqueue_can_be_undone(self):          # 2026-12-03 用户：“类似的事都应该有撤销或者取消的接口”
        E.choose('claude'); self.ok('/api/chat/send', {'text': '慢慢来'}); self.wait_for(lambda s: s['busy'])
        ids = [self.ok('/api/chat/send', {'text': t, 'mode': 'queue'})['queued'] for t in ('第一条', '第二条', '第三条')]
        texts = lambda: [x['text'] for x in self.state()['queue']]
        self.ok('/api/chat/unqueue', {'id': ids[1]}); self.assertEqual(texts(), ['第一条', '第三条'])
        self.assertEqual(self.req('/api/chat/requeue', {'id': ids[1]}, page_=False)[0], 403)
        self.ok('/api/chat/requeue', {'id': ids[1]}); self.assertEqual(texts(), ['第一条', '第二条', '第三条'])            # 放回原来的位置
        code, out = self.req('/api/chat/requeue', {'id': ids[1]}); self.assertFalse(out['ok'])
        self.ok('/api/chat/unqueue', {'id': ids[1]}); self.ok('/api/chat/unqueue', {'id': ids[0]}); self.assertEqual(texts(), ['第三条'])
        self.ok('/api/chat/requeue', {'id': ids[1]}); self.assertEqual(texts(), ['第二条', '第三条'], '前一条不在了：放最前面，不按老位置号排到后面')
        self.ok('/api/chat/requeue', {'id': ids[0]}); self.assertEqual(texts(), ['第一条', '第二条', '第三条'])
        self.ok('/api/chat/stop')

    def test_requeue_when_idle_sends_it(self):        # 删排队的时候 AI 正好做完：放回来要接着发，不能卡在队列里
        E.choose('claude'); self.ok('/api/chat/send', {'text': '稍等一下'}); self.wait_for(lambda s: s['busy'])
        q = self.ok('/api/chat/send', {'text': '稍等 放回来的', 'mode': 'queue'})['queued']
        self.ok('/api/chat/unqueue', {'id': q}); self.idle(40)
        self.ok('/api/chat/requeue', {'id': q}); s = self.idle(40)
        self.assertEqual([m['text'] for m in s['messages'] if m['role'] == 'me'][-1], '稍等 放回来的'); self.assertEqual(s['queue'], [])

    def test_stop_keeps_queue_for_user(self):
        E.choose('claude'); self.ok('/api/chat/send', {'text': '慢慢来'}); self.wait_for(lambda s: s['busy'] and self.last_ai(s)['steps'])
        self.ok('/api/chat/send', {'text': '稍等 下一件', 'mode': 'queue'})
        self.ok('/api/chat/stop'); time.sleep(1); s = self.state()
        self.assertFalse(s['busy']); self.assertEqual(self.last_ai(s)['state'], '已停止'); self.assertTrue(s['held'], '停了：排队的不自动发')
        self.assertEqual(len(s['queue']), 1)
        self.ok('/api/chat/next'); s = self.idle(); self.assertEqual(self.last_ai(s)['state'], '完成'); self.assertIn('下一件', [m for m in s['messages'] if m['role'] == 'me'][-1]['text'])

    def test_interject_claude_goes_into_running_turn(self):
        E.choose('claude'); self.ok('/api/chat/send', {'text': '做事，等插话'}); s = self.wait_for(lambda s: s['busy'] and self.last_ai(s)['steps'])
        self.assertEqual(s['inter'], 'live')
        out = self.ok('/api/chat/send', {'text': '底色改成半透明', 'mode': 'inter'}); self.assertEqual(out['inter'], 'live')
        s = self.idle(); ais = [m for m in s['messages'] if m['role'] == 'ai']
        self.assertEqual(len(ais), 1, '真插进这一轮：不另开一条回复'); self.assertIn('收到插话：底色改成半透明', ais[0]['text'])
        self.assertEqual(s['messages'][-2]['inter'], '插入', '插话排在它插进去的那条回复前面'); self.assertEqual(s['messages'][-1]['role'], 'ai')
        self.assertTrue(any('AI 看到了你插的话' in x['text'] for x in ais[0]['steps']), ais[0]['steps'])
        self.assertEqual(len(self.runs()), 1, '没有重起 AI')

    def test_send_now_while_background_task_runs(self):
        """2026-12-01 用户：“这个发信息框我点击不了，点击它没发出去这排队的信息”。AI 一轮说完、后台命令还在跑时，
        “现在发”要真送进去（以前一轮说完就关了标准输入，那条悄悄换个号又排回去，看着像没反应）。"""
        E.choose('claude'); self.ok('/api/chat/send', {'text': '后台渲染字幕'})
        self.wait_for(lambda s: s['busy'] and '字幕在后台重出' in (self.last_ai(s).get('text') or ''))
        q = self.ok('/api/chat/send', {'text': '底框改深海蓝', 'mode': 'queue'})['queued']
        out = self.ok('/api/chat/now', {'id': q}); self.assertEqual(out['inter'], 'live', out)
        s = self.idle(); ai = self.last_ai(s)
        self.assertIn('收到插话：底框改深海蓝', ai['text']); self.assertEqual(ai['state'], '完成'); self.assertEqual(s['queue'], [])
        self.assertFalse(any('没能现在送进去' in (m.get('text') or '') for m in s['messages']))

    def test_send_now_late_keeps_item_and_says_why(self):
        """真送不进去（AI 已经在收尾）：原样放回队列最前面（号不变），对话里说一句为什么、什么时候发。"""
        talk = self.srv.chat; talk.edit(lambda d: d.update(queue=[{'id': 'q1', 'at': 'x', 'text': '第一条'}, {'id': 'q2', 'at': 'x', 'text': '第二条'}]))
        class Closed:
            def say(self, t): return False
        talk.live, talk.cur_mid = Closed(), None
        talk.thread = threading.Thread(target=time.sleep, args=(1.5,)); talk.thread.start()       # 看着在忙
        out = talk.send_now('q2'); self.assertEqual(out['inter'], 'late')
        d = talk.load(); self.assertEqual([x['id'] for x in d['queue']], ['q2', 'q1'], '原样放回最前面，号不变')
        self.assertIn('没能现在送进去', d['messages'][-1]['text']); self.assertIn('自动先发它', d['messages'][-1]['text'])
        talk.thread.join(); talk.live = None

    def test_interject_codex_stops_and_resumes(self):
        E.choose('codex'); self.ok('/api/chat/send', {'text': '慢慢整理素材'}); s = self.wait_for(lambda s: s['busy'] and self.last_ai(s)['steps'])
        self.assertEqual(s['inter'], 'restart')
        out = self.ok('/api/chat/send', {'text': '先别整理了，改字', 'mode': 'inter'}); self.assertEqual(out['inter'], 'restart')
        s = self.idle(); ais = [m for m in s['messages'] if m['role'] == 'ai']
        self.assertEqual(ais[-2]['state'], '被插话打断'); self.assertEqual(ais[-1]['state'], '完成'); self.assertIn('接着做：先别整理了，改字', ais[-1]['text'])
        self.assertEqual(self.runs()[-1]['argv'][:3], ['exec', 'resume', 'T-chat'], '接着同一条会话')
        self.assertEqual([m for m in s['messages'] if m['role'] == 'me'][-1]['inter'], '重跑')

    def test_interject_gate_still_blocked(self):
        E.choose('claude'); self.ok('/api/chat/send', {'text': '做事，等插话'}); self.wait_for(lambda s: s['busy'] and self.last_ai(s)['steps'])
        out = self.ok('/api/chat/send', {'text': '导出吧', 'mode': 'inter'}); self.assertEqual(out.get('gate'), 'export')
        self.ok('/api/chat/stop'); self.idle()

    def test_stop_does_not_hang_on_child_holding_output(self):
        """2026-11-30 用户：点停止后一直“回复中”。AI 跑的命令另开了进程组、占着输出通道：停止要连它一起收掉，几秒内标成已停止。"""
        E.choose('claude'); self.ok('/api/chat/send', {'text': '占着输出'}); self.wait_for(lambda s: s['busy'] and self.last_ai(s)['steps'])
        kid = self.probe()['kid']; t = time.time(); self.ok('/api/chat/stop')
        s = self.wait_for(lambda s: not s['busy'], 12); self.assertLess(time.time() - t, 12)
        self.assertEqual(self.last_ai(s)['state'], '已停止')
        time.sleep(0.3)
        with self.assertRaises(ProcessLookupError): os.kill(kid, 0)


class AiPics(Base):
    """AI 回复里提到的图片直接显示在对话里（2026-12-01 用户：“abc样式我看不到啊”“我觉得这个应该解决一下，在对话框里”）。
    服务起法和 ProjectChat 一样；不继承它（免得把它的测试再跑一遍）。"""
    img, get, wait_for, idle = QueueInterImage.img, QueueInterImage.get, QueueInterImage.wait_for, QueueInterImage.idle

    def setUp(self):
        super().setUp()
        self.pd, self.job, _ = project(self.tmp); self.srv = W.make_server(self.job, 0, FakeDV())
        self.port = self.srv.server_address[1]; self.base = f'http://127.0.0.1:{self.port}'; self.cookie = W.cookie_header(self.base)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.dir = self.pd / '02_制作' / '字幕样张 1201'; self.dir.mkdir(parents=True)          # 带空格的文件夹（真项目名也有空格、中文逗号）
        for n in ('A_深海蓝.png', 'B_标题蓝.jpg', 'C_实黑.webp'): (self.dir / n).write_bytes(tiny_png())
        (self.dir / '说明.txt').write_text('不是图片', encoding='utf-8'); (self.dir / '.隐藏.png').write_bytes(tiny_png())
        self.out = Path(tempfile.mkdtemp()).resolve() / '外面'; self.out.mkdir(); self.addCleanup(shutil.rmtree, self.out.parent, True); (self.out / '外面.png').write_bytes(tiny_png())
        (self.dir / '指到外面.png').symlink_to(self.out / '外面.png')
        (self.pd / '指到外面的文件夹').symlink_to(self.out, target_is_directory=True)

    def tearDown(self):
        with contextlib.suppress(Exception): self.srv.chat.stop()
        self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def names(self, text): return [x['name'] for x in self.srv.chat.find_pics(text)]

    def test_find_pics(self):
        d = self.dir
        self.assertEqual(self.names(f'样张在 {d}/B_标题蓝.jpg，你看看。'), ['B_标题蓝.jpg'], '完整路径（中间有空格、后面跟中文逗号）')
        self.assertEqual(self.names(f'在 `{d}/`：A 我推荐'), ['A_深海蓝.png', 'B_标题蓝.jpg', 'C_实黑.webp'], '文件夹：里面的图按名字排，txt、隐藏文件、指到外面的软链接都不要')
        self.assertEqual(self.names(f'在 {d}\n下一行'), ['A_深海蓝.png', 'B_标题蓝.jpg', 'C_实黑.webp'], '不带反引号的文件夹')
        self.assertEqual(self.names('看 `02_制作/字幕样张 1201/C_实黑.webp` 和 02_制作/字幕样张\u00a01201/x.png'), ['C_实黑.webp'], '相对项目文件夹的路径')
        self.assertEqual(self.names(f'{d}/A_深海蓝.png 和 `{d}/A_深海蓝.png` 又说一遍 {d}/A_深海蓝.png'), ['A_深海蓝.png'], '去重')
        self.assertEqual(self.names(f'{d}/说明.txt、{self.out}/外面.png、`{self.out}`、{d}/../../项目.json、`../外面/外面.png`、{d}/指到外面.png、`指到外面的文件夹`、/etc/passwd'), [], '不是图片、项目外面、软链接指到外面、带 .. 的都不要')
        self.assertEqual(self.names('这一句没有路径，只有 A/B/C 三个选项'), [])
        many = self.pd / '02_制作' / '很多'; many.mkdir()
        for i in range(15): (many / f'{i:02d}.png').write_bytes(tiny_png())
        self.assertEqual(len(self.names(f'`{many}` 和 {d}')), C.PICS_MAX, f'一句最多 {C.PICS_MAX} 张')

    def test_reply_shows_pics_and_endpoint(self):
        self.ok('/api/chat/send', {'text': f'看样张 {self.dir}'}); s = self.idle(); m = self.last_ai(s)
        self.assertEqual([x['name'] for x in m.get('pics') or []], ['A_深海蓝.png', 'B_标题蓝.jpg', 'C_实黑.webp'], '回复里写了样张文件夹：记下里面的图')
        self.assertEqual(m['options'], ['A 深海蓝', 'B 标题蓝', 'C 实黑'], '选项照旧变成按钮，用户点或直接打字回')
        told = ' '.join(self.runs()[-1]['argv'])                       # Claude：规矩在系统提示参数里
        self.assertIn('图会直接显示在对话里', told, '提示里告诉 AI：写出图片的完整路径就会显示'); self.assertIn('不要叫用户自己去打开文件夹', told)
        q = lambda p: '/api/chat/pic?p=' + urllib.parse.quote(str(p))
        for x in m['pics']: self.assertEqual(self.get(q(x['p'])), (200, Path(x['p']).read_bytes()))
        self.assertEqual(self.get(q(m['pics'][0]['p']), cookie=False)[0], 404, '没带页面 cookie 不给看')
        fn = self.img()[1]['image']['file']
        self.assertEqual(self.get(q(self.job.dir / '审片工作台' / '对话附件' / fn))[0], 200, '对话附件里的图也能看')
        for bad in (self.dir / '说明.txt', self.out / '外面.png', self.dir / '指到外面.png', self.pd / '指到外面的文件夹' / '外面.png',
                    f'{self.dir}/../../02_制作/字幕样张 1201/A_深海蓝.png', '02_制作/字幕样张 1201/A_深海蓝.png', self.dir / '没有.png', self.pd / '项目.json', '/etc/passwd', ''):
            self.assertEqual(self.get(q(bad))[0], 404, bad)

    def test_home_roots(self):
        home = C.Chat('home', self.tmp / '首页对话' / C.FILE, lambda: self.tmp / '首页对话' / '工作区', lambda: [], self.tmp / 'b', None, roots=lambda: [self.pd.parent])
        self.assertEqual([x['name'] for x in home.find_pics(f'`{self.dir}`')], ['A_深海蓝.png', 'B_标题蓝.jpg', 'C_实黑.webp'], '首页：放项目的文件夹里的图能看')
        self.assertEqual(home.find_pics(f'{self.out}/外面.png'), [], '首页：放项目的文件夹外面的不行')
        self.assertIsNone(home.pic_bytes(str(self.out / '外面.png'))); self.assertIsNotNone(home.pic_bytes(str(self.dir / 'A_深海蓝.png')))


class Units(unittest.TestCase):
    def test_slash_classify(self):
        from thinkcut import slash as S
        self.assertEqual(S.classify('/Volumes/work/a.mov 放进来', 'claude')['kind'], 'text')
        self.assertEqual(S.classify('/goal 做完', 'claude'), {'kind': 'ai', 'send': '/goal 做完', 'note': ''})
        self.assertEqual(S.classify('/config', 'claude')['name'], 'settings')
        self.assertEqual(S.classify('/compact', 'codex')['kind'], 'deny'); self.assertEqual(S.classify('/compact', 'claude')['send'], '/compact')
        self.assertEqual(S.classify('/thinkcut:thinkcut-edit', 'claude')['send'], '/thinkcut:thinkcut-edit')
        self.assertIn('thinkcut-cover 技能', S.classify('/thinkcut-cover', 'codex')['send'])
        self.assertEqual({c['name'] for c in S.commands('codex') if c['kind'] == 'ai'}, {'goal'})

    def test_gate_words(self):
        for t in ('导出吧', '导出整片', '出成片', '发布吧', '上传到蚁小二', '存草稿', '定稿', '帮我确认一下'): self.assertTrue(C.gate(t), t)
        for t in ('能导出了吗', '导出的成片在哪', '素材上传到项目里', '怎么发布', '这个项目到哪一步了', '把 B-roll 放进来'): self.assertFalse(C.gate(t), t)

    def test_parse_tail(self):
        body, opts, focus = C.parse_tail('好了。\n选项：A 一｜B 二|C 三\n接到项目：/Volumes/x/261127 a')
        self.assertEqual((body, opts, focus), ('好了。', ['A 一', 'B 二', 'C 三'], '/Volumes/x/261127 a'))

    def test_trash_moves_into_recycle(self):
        tmp = Path(tempfile.mkdtemp()); rb = tmp / '#recycle'; rb.mkdir(); f = tmp / 'x.txt'; f.write_text('1')
        sys.path.insert(0, str(E.PROGRAM / 'bin')); import thinkcut_trash as T
        os.environ['THINKCUT_RECYCLE_ROOT'] = str(rb)
        try: out = T.trash(f)
        finally: os.environ.pop('THINKCUT_RECYCLE_ROOT')
        self.assertFalse(f.exists()); self.assertTrue(Path(out['回收站里']).is_file()); self.assertIn('对话挪走', out['回收站里']); shutil.rmtree(tmp)


if __name__ == '__main__':
    unittest.main()
