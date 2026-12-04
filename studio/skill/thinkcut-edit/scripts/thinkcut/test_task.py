# -*- coding: utf-8 -*-
"""子任务并行（2026-12-01）离线测试：假的 AI 替身，不碰真项目、真达芬奇。
开子任务（栏目按钮、发布栏、总管 AI 的命令行）不动总对话；并发上限和排队；同一种不重开；卡片状态（在做／等达芬奇／等你看／出错）；
做完总对话里出一句、总管 AI 下一句话里补上；子任务里说话、插话、“现在发”；渲染闸门；达芬奇写入锁排队；收时间线最后一个做完才收；英文进度。"""
import json, os, subprocess, sys, tempfile, threading, time, unittest, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thinkcut import engine as E, task as T, chat as C                      # noqa: E402
from thinkcut import test_chat as TC                                         # noqa: E402  （只拿它的服务和假 AI）

PROG = Path(__file__).resolve().parents[5]
GATE = PROG / 'bin' / 'render_gate.py'


class Base(TC.ProjectChat):
    for _n in [n for n in dir(TC.ProjectChat) if n.startswith('test_')]: locals()[_n] = None      # 父类的用例 test_chat 里跑过
    del _n

    def tearDown(self):
        self.srv.tasks.stop_all(); super().tearDown()

    def task(self, tid): return self.req('/api/task?id=' + tid, page_=False)[1]

    def card(self, tid): return next(t for t in self.state()['tasks'] if t['id'] == tid)

    def until(self, fn, n=30, why='等不到'):
        t = time.time()
        while time.time() - t < n:
            v = fn()
            if v: return v
            time.sleep(0.15)
        self.fail(why)

    def plain(self):
        """子任务的第一句只发“要求”本身（假 AI 按字认做什么）：测排队、插话、出错时不让固定流程里的字干扰。"""
        old = T.ask; T.ask = lambda job, kind, want='': want; self.addCleanup(setattr, T, 'ask', old)

    def done(self, tid, n=30): return self.until(lambda: (c := self.card(tid)) and not c['busy'] and c['state'] not in ('排队', '在做') and c, n, f'子任务 {tid} 一直没做完')


class Start(Base):
    def test_page_has_task_ui(self):
        with urllib.request.urlopen(self.base + '/') as r: html = r.read().decode()
        for k in ('/api/task/', 'data-now', 'function tcard', '← 总对话', 'upask', '让 AI 写发布文案', '开始写发布文案', 'ptask', '让 AI 出各平台标题', '/api/platform-title', 'window.tcChat.task', '/api/col/start'): self.assertIn(k, html)

    def test_user_ok_done_task_and_undo(self):
        """2026-12-03 用户：“这里怎没有我确认的选项了”——子任务做完等你看，事项卡上点“✓ 可以”收进已解决，能撤回；只收页面的。"""
        E.choose('claude'); tid = self.ok('/api/col/start', {'column': '封面'})['task']; self.done(tid)
        self.assertNotIn('T:' + tid, [c['id'] for c in self.req('/api/data', page_=False)[1]['things']])                  # 封面子任务在封面栏里看（2026-12-03 起事项只收动画、审片）
        self.assertIn('steps', self.card(tid)); self.assertIn('reply', self.card(tid))                                     # 封面栏里能点开看每一步
        code, _ = self.req('/api/task/ok', {'task': tid}, page_=False); self.assertEqual(code, 403)
        self.ok('/api/task/ok', {'task': tid}); self.assertTrue(self.card(tid)['ok'])
        self.ok('/api/task/ok', {'task': tid, 'on': False}); self.assertFalse(self.card(tid)['ok'])
        with urllib.request.urlopen(self.base + '/') as r: self.assertIn("post('/api/task/ok'", r.read().decode())

    def test_column_button_opens_task_not_touching_main(self):
        """栏目“开始做封面”：开子任务（新会话、不带总对话），总对话不存档、不换会话，只多一张卡片。"""
        E.choose('claude'); self.say('这个项目到哪一步了'); main_sid = E.load(self.job)['sessions']['claude']['id']; n0 = len(self.state()['messages'])
        code, _ = self.req('/api/col/start', {'column': '封面'}, page_=False); self.assertEqual(code, 403, '只收页面上点的')
        out = self.ok('/api/col/start', {'column': '封面'}); tid = out['task']; self.assertEqual(out['title'], '做封面')
        c = self.done(tid); self.assertEqual(c['state'], '等你看', '封面的固定流程最后要用户挑（假 AI 给了选项）')
        s = self.state(); self.assertEqual(s.get('narch'), 0, '总对话不存档'); self.assertEqual(E.load(self.job)['sessions']['claude']['id'], main_sid, '总对话的会话号不动')
        roles = [m['role'] for m in s['messages'][n0:]]; self.assertEqual(roles, ['task', 'note'], '总对话里只多一张卡片和一句结果')
        self.assertIn('做好了，等你看', s['messages'][-1]['text']); self.assertEqual(s['messages'][-1]['actions'][0], {'label': '打开子任务', 'task': tid})
        run = self.runs()[-1]; argv = run['argv']
        self.assertNotIn('--resume', argv, '子任务新开会话'); self.assertNotEqual(argv[argv.index('--session-id') + 1], main_sid)
        for k in ('thinkcut-cover', '--publish 封面', '我的经验', str(self.pd)): self.assertIn(k, run['said'])
        self.assertIn('子任务', argv[argv.index('--append-system-prompt') + 1]); self.assertEqual(C.gate(run['said']), [])
        env = run['env']; self.assertEqual(env['THINKCUT_AI_SCOPE'], 'task'); self.assertTrue(env['THINKCUT_DV_WAIT_FILE'].endswith('等达芬奇.json'))
        self.assertEqual(env['THINKCUT_DV_WAIT'], str(E.DV_WAIT)); self.assertEqual(env['THINKCUT_RENDER_GATE'], str(GATE))
        t = self.task(tid); self.assertEqual([m['role'] for m in t['messages']], ['me', 'ai']); self.assertTrue(t['messages'][0]['text'].startswith('做封面（审片台按钮）'))
        self.assertEqual(t['task']['id'], tid)
        # 下一句总对话：总管 AI 知道子任务的结果
        self.say('封面怎么样了'); p = self.runs()[-1]['said']; self.assertIn('子任务「做封面」等你看', p)
        self.say('还有呢'); self.assertNotIn('子任务「做封面」等你看', self.runs()[-1]['said'], '结果只补一次')
        a = self.req('/api/chat/archives', page_=False)[1]['archives']; self.assertEqual(a[0]['id'], 'task-' + tid, '做完的子任务在“以前的对话”里')
        self.assertEqual(self.req('/api/chat/archive?id=task-' + tid, page_=False)[1]['messages'], t['messages'])

    def test_publish_and_nav_buttons_open_tasks(self):
        E.choose('codex')
        tid = self.ok('/api/task/start', {'kind': '简介标签'})['task']; self.assertEqual(self.done(tid)['state'], '做完', '发布栏没新发东西：做完')
        from thinkcut import board as B
        self.srv.tasks.get(tid).edit(lambda m: m.update(started='2000-01-01 00:00:00')); p = self.tmp / 'c.png'; p.write_bytes(b'\x89PNG\r\n\x1a\n' + b'0' * 30)
        B.publish(self.job, '封面', '封面', '选一个', '多选一', [p, p]); self.assertTrue(self.srv.tasks.awaiting(type('X', (), {'meta': lambda s: {'kind': '封面', 'started': '2000-01-01 00:00:00'}})()), '那一栏开始以后发了新的：等你看')
        said = self.runs()[-1]['said']; self.assertIn('copy-apply', said); self.assertIn('各平台标题.md', said); self.assertIn('改字 --draft', said); self.assertEqual(C.gate(said), [])
        self.assertEqual(self.runs()[-1]['env']['THINKCUT_AI_SCOPE'], 'task')
        tid = self.ok('/api/task/start', {'kind': '各平台标题'})['task']; self.done(tid)                        # 2026-12-03：发布栏“让 AI 出各平台标题”
        said = self.runs()[-1]['said']; self.assertIn('references/各平台标题.md', said); self.assertIn('## 各平台标题', said); self.assertIn('不存草稿、不上传', said); self.assertEqual(C.gate(said), [])
        code, out = self.req('/api/task/start', {'kind': '导出'}); self.assertFalse(out['ok']); self.assertIn('种类只能是', out['error'])
        code, out = self.req('/api/task/start', {'kind': '其他', 'want': '导出成片吧'}); self.assertFalse(out['ok']); self.assertIn('亲手点', out['error'], '导出、发布在子任务里也不收')

    def test_offline_refuses(self):
        os.environ['FAKE_LOGGED'] = '0'; E._cache.clear(); E.choose('codex')
        code, out = self.req('/api/col/start', {'column': '动画'}); self.assertFalse(out['ok']); self.assertIn('登录', out['error'])
        self.assertEqual(self.state()['tasks'], [])


class Concurrency(Base):
    def test_limit_queue_and_same_kind(self):
        """并发上限：超了排队，前面的停了／做完按先后开；同一种在做时不重开。"""
        E.choose('codex'); self.srv.tasks._limit = 2; self.plain()
        a = self.ok('/api/task/start', {'kind': '其他', 'want': '慢慢做第一件'})['task']
        b = self.ok('/api/task/start', {'kind': '动画', 'want': '慢慢做'})['task']
        c = self.ok('/api/task/start', {'kind': '封面', 'want': '慢慢做'})
        self.assertEqual(c['state'], '排队'); c = c['task']
        self.until(lambda: self.card(a)['busy'] and self.card(b)['busy'], why='两个都开始')
        self.assertEqual(self.card(c)['state'], '排队'); self.assertEqual(len(self.srv.tasks.running()), 2)
        code, out = self.req('/api/task/start', {'kind': '动画'}); self.assertIn('已经在做了', out['error'])
        self.assertEqual(self.ok('/api/chat/send', {'text': '这个项目到哪一步了'}).get('reply') is not None, True, '总对话照常能说话，不被子任务占着')
        self.ok('/api/task/stop', {'task': a})
        self.until(lambda: self.card(c)['busy'], why='停了一个，排队的接上')
        self.assertEqual(self.card(a)['state'], '已停止'); self.assertTrue(any('停下了' in m['text'] for m in self.state()['messages'] if m['role'] == 'note'))
        self.ok('/api/task/stop', {'task': b}); self.ok('/api/task/stop', {'task': c})

    def test_card_shows_waiting_for_davinci(self):
        E.choose('codex'); self.plain(); tid = self.ok('/api/task/start', {'kind': '导航条', 'want': '慢慢做'})['task']
        self.until(lambda: self.card(tid)['state'] == '在做')
        t = self.srv.tasks.get(tid); (t.dir / T.WAIT_DV).write_text(json.dumps({'等': '达芬奇', '进程': os.getpid()}), encoding='utf-8')
        self.assertEqual(self.card(tid)['state'], '等达芬奇')
        (t.dir / T.WAIT_DV).write_text(json.dumps({'等': '达芬奇', '进程': 999999}), encoding='utf-8')
        self.assertEqual(self.card(tid)['state'], '在做', '写记号的进程不在了：残留不算'); self.assertFalse((t.dir / T.WAIT_DV).exists())
        (t.dir / T.WAIT_RENDER).write_text(json.dumps({'等': '渲染', '进程': os.getpid()}), encoding='utf-8'); self.assertEqual(self.card(tid)['state'], '等渲染')

    def test_error_card(self):
        E.choose('codex'); self.plain(); tid = self.ok('/api/task/start', {'kind': '其他', 'want': 'fail 一下'})['task']
        c = self.done(tid); self.assertEqual(c['state'], '出错'); self.assertIn('网络', c['error'])
        self.assertIn('出错了', self.state()['messages'][-1]['text'])


class TalkInTask(Base):
    def test_send_queue_now_in_task(self):
        """子任务里也能说话、排队、“现在发”（Claude 真插进这一轮）。"""
        E.choose('claude'); self.plain(); tid = self.ok('/api/task/start', {'kind': '其他', 'want': '等插话'})['task']
        self.until(lambda: self.task(tid)['busy'] and self.srv.tasks.get(tid).chat.live)
        q = self.ok('/api/task/send', {'task': tid, 'text': '标题用红色', 'mode': 'queue'})['queued']
        self.assertEqual([x['text'] for x in self.task(tid)['queue']], ['标题用红色'])
        out = self.ok('/api/task/now', {'task': tid, 'id': q}); self.assertEqual(out['inter'], 'live')
        self.done(tid); t = self.task(tid)
        self.assertEqual(t['queue'], [], '从队列里拿出来了'); self.assertIn('收到插话：标题用红色', [m for m in t['messages'] if m['role'] == 'ai'][-1]['text'])
        self.assertTrue(any(m.get('inter') == '插入' for m in t['messages']))

    def test_main_now_codex_restarts(self):
        """总对话的“现在发”：Codex 停下这一步，带着这句接着做；AI 没在忙就直接发。"""
        E.choose('codex'); self.ok('/api/chat/send', {'text': '慢慢看'})
        self.until(lambda: self.state()['busy'] and self.srv.chat.proc)
        q = self.ok('/api/chat/send', {'text': '先做封面', 'mode': 'queue'})['queued']
        out = self.ok('/api/chat/now', {'id': q}); self.assertEqual(out['inter'], 'restart')
        s = self.wait_done(); self.assertIn('接着做：先做封面', s['messages'][-1]['text']); self.assertEqual(s['queue'], [])
        q = self.srv.chat.enqueue('稍等一下', [], [])['queued']
        out = self.ok('/api/chat/now', {'id': q}); self.assertIn('reply', out, '没在忙：直接发')
        code, out = self.req('/api/chat/now', {'id': 'nope'}); self.assertIn('不在排队里', out['error'])


class ManagerCli(Base):
    def test_manager_command_opens_task(self):
        """总管 AI 跑 thinkcut_edit.py task start：交请求单，审片台服务接住开子任务；task list 看状态。"""
        E.choose('codex')
        cmd = [sys.executable, str(E.SCRIPT), 'task', 'start', '导航条', '章节名用四个字', '--dir', str(self.job.dir)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout); self.assertIn('开了子任务「出章节导航条」', r.stdout)
        c = self.state()['tasks'][0]; self.assertEqual((c['by'], c['want']), ('总管 AI', '章节名用四个字'))
        self.done(c['id']); self.assertIn('章节名用四个字', self.runs()[-1]['said'])
        r = subprocess.run([sys.executable, str(E.SCRIPT), 'task', 'list', '--dir', str(self.pd)], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertIn('出章节导航条', r.stdout)
        r = subprocess.run([*cmd[:4], '乱写', '--dir', str(self.job.dir)], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL); self.assertNotEqual(r.returncode, 0)
        p = self.srv.chat.prompt('claude', '封面和导航条一起做', None)[0]
        self.assertIn('task start <种类>', p); self.assertIn('总管', p)


class Tidy(unittest.TestCase):
    def test_last_one_tidies_and_waits_for_lock(self):
        """收时间线：第一个开始时记一份，最后一个做完才收；达芬奇被别人写着就后台等写完再收，结果写进总对话。"""
        calls, said = [], []
        class F:
            busy = [True, False]
            def before(s): calls.append('before'); return ['主线']
            def run(s, snap, logs): calls.append(('run', tuple(snap), tuple(logs))); return ('收掉了 1 条', s.busy.pop(0))
        g = T.TidyGroup(F(), say=said.append, tick=0.05)
        self.assertEqual(g.before(), ['主线']); g.before(); self.assertEqual(calls, ['before'], '第二个开始不再记')
        self.assertEqual(g.after(None, 'a.jsonl'), '', '还有一个在做：不收'); self.assertEqual(len(calls), 1)
        self.assertEqual(g.after(None, 'b.jsonl'), '收掉了 1 条'); self.assertEqual(calls[1], ('run', ('主线',), ('a.jsonl', 'b.jsonl')))
        t = time.time()
        while not said and time.time() - t < 5: time.sleep(0.05)
        self.assertEqual(said, ['收掉了 1 条'], '第一次被占着：等写完再收，写进总对话')


SLOT = '''
import sys, time, importlib.util
spec = importlib.util.spec_from_file_location("g", sys.argv[1]); g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
t0 = time.time()
with g.slot("测试"):
    print(f"got {time.time() - t0:.2f}", flush=True); time.sleep(float(sys.argv[2]))
'''


class Gate(unittest.TestCase):
    def test_render_gate_queues(self):
        """渲染闸门：同时最多 N 个，多的排队（等的时候写记号），前面的做完就接上；名额里起的子进程不再另拿。"""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); (d / 's.py').write_text(SLOT, encoding='utf-8')
            env = {**os.environ, 'THINKCUT_RENDER_DIR': str(d / 'slots'), 'THINKCUT_RENDER_SLOTS': '2', 'THINKCUT_RENDER_WAIT_FILE': str(d / '等渲染.json')}
            env.pop('THINKCUT_RENDER_SLOT', None)
            ps = [subprocess.Popen([sys.executable, str(d / 's.py'), str(GATE), '2'], env=env, stdout=subprocess.PIPE, text=True) for _ in range(2)]
            for p in ps: self.assertTrue(p.stdout.readline().startswith('got'))
            q = subprocess.Popen([sys.executable, str(d / 's.py'), str(GATE), '0'], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(0.6); self.assertTrue((d / '等渲染.json').exists(), '第三个在排队'); self.assertIsNone(q.poll())
            out, err = q.communicate(timeout=20)
            self.assertGreater(float(out.split()[1]), 1.0, '等前面的做完才拿到'); self.assertIn('排队', err); self.assertFalse((d / '等渲染.json').exists())
            for p in ps: p.wait(10)
            env['THINKCUT_RENDER_SLOT'] = '0'
            r = subprocess.run([sys.executable, str(d / 's.py'), str(GATE), '0'], env=env, capture_output=True, text=True, timeout=10)
            self.assertTrue(r.stdout.startswith('got 0.0'), '已经在名额里（父进程拿过）：直接做')

    def test_defaults(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('rg', GATE); g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
        n = os.cpu_count() or 4
        self.assertEqual(g.default_slots(), max(1, n // 4))
        with tempfile.TemporaryDirectory() as d:
            os.environ['THINKCUT_AI_SETTINGS'] = str(Path(d) / 's.json')
            try:
                self.assertEqual(E.task_limit(), max(1, n // 2)); self.assertEqual(E.render_slots(), max(1, n // 4))
                E.write_settings(**{'子任务上限': 3, '渲染并发': 2}); self.assertEqual((E.task_limit(), E.render_slots()), (3, 2))
            finally: os.environ.pop('THINKCUT_AI_SETTINGS', None)


HOLDER = '''
import fcntl, sys, time
f = open(sys.argv[1], "a+"); fcntl.flock(f, fcntl.LOCK_EX); print("held", flush=True); time.sleep(float(sys.argv[2]))
'''
LOCKER = '''
import sys, time
sys.path.insert(0, sys.argv[1])
from thinkcut import resolve
t0 = time.time(); resolve.lock(None, "测试写达芬奇"); print(f"got {time.time() - t0:.2f}", flush=True)
'''


class DvLock(unittest.TestCase):
    def test_background_ai_waits_for_davinci(self):
        """达芬奇写入锁：后台 AI 里（THINKCUT_DV_WAIT）拿不到就排队等，等的时候写“等达芬奇”记号；不在后台 AI 里照旧马上停下说明。"""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); (d / 'h.py').write_text(HOLDER, encoding='utf-8'); (d / 'l.py').write_text(LOCKER, encoding='utf-8')
            env = {**os.environ, 'THINKCUT_RESOLVE_LOCK': str(d / 'lock')}; env.pop('THINKCUT_DV_WAIT', None)
            scripts = str(Path(__file__).resolve().parents[1])
            h = subprocess.Popen([sys.executable, str(d / 'h.py'), str(d / 'lock'), '2'], stdout=subprocess.PIPE, text=True); self.assertEqual(h.stdout.readline().strip(), 'held')
            r = subprocess.run([sys.executable, str(d / 'l.py'), scripts], env=env, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(r.returncode, 0); self.assertIn('占用', r.stdout + r.stderr, '不在后台 AI 里：照旧不等')
            w = subprocess.Popen([sys.executable, str(d / 'l.py'), scripts], env={**env, 'THINKCUT_DV_WAIT': '30', 'THINKCUT_DV_WAIT_FILE': str(d / '等达芬奇.json')},
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(0.5); self.assertTrue((d / '等达芬奇.json').exists(), '排队时卡片能看到“等达芬奇”')
            out, err = w.communicate(timeout=30); h.wait(10)
            self.assertEqual(w.returncode, 0, err); self.assertGreater(float(out.split()[1]), 1.0); self.assertFalse((d / '等达芬奇.json').exists())


class Chinese(unittest.TestCase):
    def test_english_progress(self):
        self.assertTrue(E.english('Rendered (15915 frames). Checking a few frames…')); self.assertFalse(E.english('渲染完了，抽几帧看看 frames'))
        self.assertEqual(E.tool_step('Bash', {'command': 'python3 thinkcut_edit.py nav x', 'description': 'Place nav bar into timeline'}), '运行剪辑程序：nav')
        self.assertEqual(E.tool_step('Bash', {'command': 'ls', 'description': '看看素材'}), '看看素材')
        for k in ('两个命令之间顺口说的短句', 'TodoWrite'): self.assertIn(k, E.LANG)


if __name__ == '__main__':
    unittest.main()
