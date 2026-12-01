# -*- coding: utf-8 -*-
"""QA 走查（2026-11-29，261114 真片子上查出来的三件事）离线测试，run_tests.sh 会跑。达芬奇、AI 都是替身。
1. 审片栏：达芬奇开着的工程、时间线不是这个项目该看的那条就不播不跳不截，带上现在开着什么、该切到哪；“切到审核线”先保存再切；
   换口播后审核线要重建，页面数据里说出来，一键交给后台 AI。
2. 章节导航条：审片栏的入口（没有→添加；有文字初稿→确认出条；出过条→只显示状态）；两处固定提示写明“时间线／导航条／章节条／进度条”都指章节导航条和做法。
3. 按空格小服务不进程序坞。"""
import json, os, shutil, sys, tempfile, threading, time, unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thinkcut import workbench as W, resolve, engine, chat          # noqa: E402
from thinkcut.common import Job, wj, rj                              # noqa: E402
from thinkcut import test_chat as TC                                 # noqa: E402
from thinkcut.test_workbench import film                             # noqa: E402
os.environ['THINKCUT_NO_OPEN'] = '1'


class TL:
    def __init__(s, name, frames=900): s.name, s.frames, s.tc = name, frames, '01:00:10:15'
    def GetName(s): return s.name
    def GetSetting(s, k): return '29.97'
    def GetStartTimecode(s): return '01:00:00:00'
    def GetCurrentTimecode(s): return s.tc
    def SetCurrentTimecode(s, tc): s.tc = tc; return True
    def GetStartFrame(s): return 108000
    def GetEndFrame(s): return 108000 + s.frames


class Proj:
    def __init__(s, name, *tls): s.name, s.tls, s.tl, s.rendering = name, list(tls), tls[0], False
    def GetName(s): return s.name
    def GetCurrentTimeline(s): return s.tl
    def IsRenderingInProgress(s): return s.rendering
    def GetTimelineCount(s): return len(s.tls)
    def GetTimelineByIndex(s, i): return s.tls[i - 1]
    def SetCurrentTimeline(s, tl): s.tl = tl; return True


class Resolve:
    """替身达芬奇：一个库里几个工程，记下保存了谁、打开了谁。"""
    def __init__(s, *projects): s.projects = {p.name: p for p in projects}; s.cur = projects[0]; s.page = 'edit'; s.log = []
    def GetProjectManager(s): return s
    def GetCurrentProject(s): return s.cur
    def GetCurrentPage(s): return s.page
    def OpenPage(s, pg): s.page = pg; s.log.append(('page', pg)); return True
    def SaveProject(s): s.log.append(('save', s.cur.name)); return True
    DBS = [{'DbType': 'Disk', 'DbName': '库'}, {'DbType': 'PostgreSQL', 'DbName': '协作库'}]
    db = DBS[0]
    def GetCurrentDatabase(s): return s.db
    def GetDatabaseList(s): return list(s.DBS)
    def SetCurrentDatabase(s, d):                          # 换库：达芬奇自己开一个 Untitled Project
        s.db = d; s.log.append(('db', d['DbName'])); s.cur = Proj('Untitled Project', TL('Timeline 1')); return True
    def GotoRootFolder(s): return True
    def GetCurrentFolder(s): return ''
    def OpenFolder(s, f): return True
    def GetProjectListInCurrentFolder(s): return list(s.projects) if s.db == s.DBS[0] else []
    def LoadProject(s, n):
        if s.db != s.DBS[0] or n not in s.projects: return None
        s.cur = s.projects[n]; s.log.append(('load', n)); return s.cur


class DVLine(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.job = film(self.tmp)
        self.job.cfg['main_timeline'] = 'v1_主线'; self.job.save(); self.job = Job(self.tmp)
        self.mine = Proj('测试工程', TL('v1_卡点审核'), TL('v1_主线'), TL('v1_口播修音'), TL('别的线', 500)); self.other = Proj('Untitled Project', TL('Timeline 1'))
        self.r = Resolve(self.mine, self.other)
        self.conn = resolve.connect; resolve.connect = lambda: self.r; self.dv = W.DV(self.job)
        self.env = os.environ.get('THINKCUT_RESOLVE_LOCK'); os.environ['THINKCUT_RESOLVE_LOCK'] = str(self.tmp / 'lock')
        class K:
            sent = 0
            def space(s): s.sent += 1
        self.k, keep = K(), W.KEYS; W.KEYS = self.k; self.addCleanup(setattr, W, 'KEYS', keep)

    def tearDown(self):
        resolve.connect = self.conn; shutil.rmtree(self.tmp, ignore_errors=True)
        if self.env is None: os.environ.pop('THINKCUT_RESOLVE_LOCK', None)
        else: os.environ['THINKCUT_RESOLVE_LOCK'] = self.env

    def no_review(self):
        cfg = rj(self.tmp / 'job.json'); cfg.pop('review_timeline'); wj(self.tmp / 'job.json', cfg); self.job = Job(self.tmp); self.dv = W.DV(self.job)

    def refused(self, wrong):
        """开错了：状态、播放、跳转、截图都不做，报同一种错。"""
        for fn in (self.dv.status, self.dv.toggle_play, lambda: self.dv.goto(3), lambda: self.dv.still(self.tmp / 'x.jpg')):
            with self.assertRaises(W.Wrong) as c: fn()
            self.assertEqual(c.exception.info['wrong'], wrong)
        self.assertEqual(self.k.sent, 0); self.assertFalse((self.tmp / 'x.jpg').exists()); self.assertIsNone(resolve._held)
        return c.exception

    def test_right_line_plays(self):
        s = self.dv.status(); self.assertEqual((s['timeline'], s['project'], s['line']), ('v1_卡点审核', '测试工程', '审核线'))
        self.dv.toggle_play(); self.assertEqual(self.k.sent, 1)

    def test_wrong_timeline_is_refused(self):
        """有审核线时只认审核线：开着主线、修音线、别的线都不播不跳不截，告诉页面现在开着什么、该切到哪。"""
        for tl in self.mine.tls[1:]:
            self.mine.tl = tl; e = self.refused('timeline')
            self.assertEqual((e.info['now_timeline'], e.info['want_timeline'], e.info['want_kind']), (tl.name, 'v1_卡点审核', '审核线'))
            self.assertIn(tl.name, str(e)); self.assertIn('v1_卡点审核', str(e))

    def test_wrong_project_is_refused(self):
        """261114 实测：达芬奇开着 Untitled Project，播放照样被接受。现在一律不接。"""
        self.r.cur = self.other; e = self.refused('project')
        self.assertEqual((e.info['now_project'], e.info['want_timeline']), ('Untitled Project', 'v1_卡点审核'))

    def test_no_review_line_follows_main(self):
        """还没有审核线（或换口播后还没重建）：看口播主线，和主线一样长的线（修音线）也行；别的线不行。页面上说清放的是哪种线。"""
        self.no_review(); self.assertEqual(self.dv.want(), ('v1_主线', '口播主线'))
        self.mine.tl = self.mine.tls[1]; self.assertEqual(self.dv.status()['line'], '口播主线')
        self.mine.tl = self.mine.tls[2]; self.assertEqual(self.dv.status()['line'], '和口播主线一样长的线')
        self.mine.tl = self.mine.tls[3]; e = self.refused('timeline'); self.assertEqual(e.info['want_kind'], '口播主线')

    def test_switch_saves_then_switches(self):
        """“切到审核线”：同一个工程里换线也先保存；开着别的工程先保存它再打开这个项目的；回剪辑页；用完放锁。"""
        self.mine.tl = self.mine.tls[1]; self.r.page = 'deliver'
        out = self.dv.switch(); self.assertEqual((out['switched'], out['kind'], out['timeline'], out['line']), ('v1_卡点审核', '审核线', 'v1_卡点审核', '审核线'))
        self.assertEqual(self.r.log, [('save', '测试工程'), ('page', 'edit')]); self.assertIsNone(resolve._held)
        self.r.log.clear(); self.other.name = '别人的片子'; self.r.projects = {'测试工程': self.mine, '别人的片子': self.other}; self.r.cur = self.other; self.mine.tl = self.mine.tls[3]
        out = self.dv.switch(); self.assertEqual(self.r.log, [('save', '别人的片子'), ('load', '测试工程'), ('page', 'edit')])       # 先存别人的，再打开这个项目的
        self.assertEqual((self.r.cur.name, self.mine.tl.name), ('测试工程', 'v1_卡点审核')); self.dv.toggle_play(); self.assertEqual(self.k.sent, 1)

    def test_project_not_found_goes_back(self):
        """这个项目的工程哪个库里都没有（库被挪走、改名）：挨个库找过以后切回原来的库、工程、时间线，不把达芬奇留在最后找的那个库的 Untitled Project 里
        （2026-11-29 实测：点“切到审核线”，工程没找到，达芬奇停在局域网协作库的 Untitled Project，用户原来开着的 261114 不见了）。"""
        self.other.name = '用户正开着的片子'; self.r.projects = {'用户正开着的片子': self.other}; self.r.cur = self.other; self.other.tls.append(TL('用户在看的线')); self.other.tl = self.other.tls[1]
        with self.assertRaisesRegex(SystemExit, '没找到工程「测试工程」。达芬奇已切回原来开着的工程「用户正开着的片子」'): self.dv.switch()
        self.assertEqual((self.r.db['DbName'], self.r.cur.name, self.r.cur.tl.name), ('库', '用户正开着的片子', '用户在看的线'))
        self.assertEqual(self.r.log[0], ('save', '用户正开着的片子')); self.assertIn(('db', '协作库'), self.r.log); self.assertIsNone(resolve._held)

    def test_switch_refuses_when_rendering_or_line_missing(self):
        self.mine.tl = self.mine.tls[1]; self.mine.rendering = True
        with self.assertRaisesRegex(W.Oops, '渲染'): self.dv.switch()
        self.assertEqual(self.r.log, []); self.mine.rendering = False
        self.mine.tls = self.mine.tls[1:]                                       # 审核线被删了
        with self.assertRaisesRegex(W.Oops, '重建'): self.dv.switch()
        self.assertIsNone(resolve._held)

    def test_proxy_passes_what_is_wrong(self):
        """子进程那头报的“开错了”原样带到服务：页面才知道该切到哪。"""
        class Conn:
            def __init__(s): s.reply = [('err', '开错了', {'wrong': 'timeline', 'want_timeline': 'v1_卡点审核'})]
            def send(s, x): pass
            def poll(s, t=0): return bool(s.reply)
            def recv(s): return s.reply.pop(0)
        class Alive:
            def is_alive(s): return True
        px = W.DVProxy(self.job); px.p, px.conn = Alive(), Conn()
        with self.assertRaises(W.Wrong) as c: px.status()
        self.assertEqual(c.exception.info['want_timeline'], 'v1_卡点审核'); self.assertIn('switch', px.LIMIT)

    def _proxy(self, playing, replies):
        """替身子进程：playing＝达芬奇在播放（不回话），发一次空格就停／再发一次又播；replies＝停着时依次回的话。"""
        t = self
        class Conn:
            def __init__(s): s.playing, s.queue, s.sent, s.replies = playing, [], [], list(replies)
            def send(s, x):
                s.sent.append(x[0])
                if not s.playing: s.queue.append(s.replies.pop(0))
                else: s.held = True
            def poll(s, t=0): return bool(s.queue)
            def recv(s): return s.queue.pop(0)
        class Keys:
            def __init__(s): s.n = 0
            def space(s):
                s.n += 1; c.playing = not c.playing
                if not c.playing and getattr(c, 'held', False): c.held = False; c.queue.append(c.replies.pop(0))   # 一暂停，卡着的那次就回话
        class Alive:
            def is_alive(s): return True
        c, k = Conn(), Keys(); px = W.DVProxy(self.job); px.p, px.conn = Alive(), c; px.PROBE = px.SETTLE = 0.05
        return px, c, k

    def test_click_while_playing_pauses_jumps_resumes(self):
        """2026-11-29 261114 用户：审片时随意点字，达芬奇的指针没跟上。播放中点字＝暂停、跳过去、接着播；停着时点字只跳不播。"""
        import contextlib as cl
        with mock.patch.object(W, 'dv_lock', lambda *a, **k: cl.nullcontext()):
            px, c, k = self._proxy(False, [('ok', {'t': 1.0}), ('ok', {'t': 9.0})])           # 停着：探一下、跳，不发空格
            with mock.patch.object(W, 'KEYS', k): out = px.goto(9.0)
            self.assertEqual((out, c.sent, k.n), ({'t': 9.0}, ['status', 'goto'], 0))
            px, c, k = self._proxy(True, [('ok', {'t': 5.0}), ('ok', {'t': 9.0})])            # 在播、服务已经知道（上一次读位置卡着）
            px.busy, px.stuck_since, c.held = True, 1.0, True
            with mock.patch.object(W, 'KEYS', k): out = px.goto(9.0)
            self.assertEqual((out, c.sent, k.n, c.playing, px.busy), ({'t': 9.0, 'resumed': True}, ['goto'], 2, True, False))
            px, c, k = self._proxy(True, [('ok', {'t': 5.0}), ('ok', {'t': 9.0})])            # 刚开始播、服务还不知道：探一下发现卡住，照样暂停、跳、接着播
            with mock.patch.object(W, 'KEYS', k): out = px.goto(9.0)
            self.assertEqual((out.get('resumed'), c.sent, k.n, c.playing), (True, ['status', 'goto'], 2, True))
            px, c, k = self._proxy(True, [('ok', {'t': 5.0}), ('err', '达芬奇正在渲染，先不跳')])   # 暂停后跳不过去：停在暂停，不接着播
            px.busy, c.held = True, True
            with mock.patch.object(W, 'KEYS', k), self.assertRaisesRegex(W.Oops, '渲染'): px.goto(9.0)
            self.assertEqual((k.n, c.playing), (1, False))
            px, c, k = self._proxy(False, [('err', '开错了', {'wrong': 'timeline'})])            # 时间线不对：不跳、不发空格
            with mock.patch.object(W, 'KEYS', k), self.assertRaises(W.Wrong): px.goto(9.0)
            self.assertEqual((c.sent, k.n), (['status'], 0))


class WrongDV(TC.FakeDV):
    """替身：达芬奇开着别的工程；点了“切到审核线”以后就对了。"""
    wrong = True; switched = 0
    def status(s):
        if s.wrong: raise W.Wrong('达芬奇开着的工程是「Untitled Project」，不是这个项目的', wrong='project', now_project='Untitled Project', now_timeline='', want_timeline='v1_卡点审核', want_kind='审核线')
        return {'timeline': 'v1_卡点审核', 'project': '测试工程', 'line': '审核线', 'page': 'edit', 'rendering': False, 't': 0.0, 'dur': 30.0}
    def goto(s, t): s.status(); return {'t': t}
    def toggle_play(s): s.status(); return {'ok': True}
    def switch(s): s.wrong = False; s.switched += 1; return {**s.status(), 'switched': 'v1_卡点审核', 'kind': '审核线'}


class Page(TC.Base):
    def setUp(self):
        super().setUp()
        self.pd, self.job, _ = TC.project(self.tmp); self.dv = WrongDV(); self.srv = W.make_server(self.job, 0, self.dv)
        self.port = self.srv.server_address[1]; self.base = f'http://127.0.0.1:{self.port}'; self.cookie = W.cookie_header(self.base)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        for x in (self.srv.chat, self.srv.runner):
            try: x.stop()
            except Exception: pass
        self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def data(self): return self.req('/api/data', page_=False)[1]

    def test_wrong_davinci_then_switch(self):
        dv = self.req('/api/dv', page_=False)[1]
        self.assertEqual((dv['ok'], dv['wrong'], dv['now_project'], dv['want_timeline'], dv['want_kind']), (False, 'project', 'Untitled Project', 'v1_卡点审核', '审核线'))
        for p, body in (('/api/play', {}), ('/api/goto', {'t': 3})):                      # 开错了：播放、跳转都不接
            out = self.req(p, body)[1]; self.assertFalse(out['ok']); self.assertIn('Untitled Project', out['error'])
        code, out = self.req('/api/dv/switch', {}, page_=False); self.assertEqual(code, 403); self.assertEqual(self.dv.switched, 0)     # 不是页面点的不切（AI、脚本不能替用户切达芬奇）
        out = self.ok('/api/dv/switch'); self.assertEqual((out['switched'], self.dv.switched), ('v1_卡点审核', 1))
        self.assertTrue(self.req('/api/dv', page_=False)[1]['ok']); self.assertTrue(self.ok('/api/play')['ok'])

    def test_review_rebuild_after_aroll_swap(self):
        """换口播后 job.json 没有审核线名、以前建过：页面数据说“要重建”和旧线名；点了交给后台 AI（走对话栏）；不用重建时点了没用。"""
        self.assertEqual(self.data()['review_need'], '')
        code, out = self.req('/api/review/rebuild', {}); self.assertFalse(out['ok'])
        cfg = rj(self.job.dir / 'job.json'); old = cfg.pop('review_timeline', None) or '审核线_v2_占位口播'; wj(self.job.dir / 'job.json', cfg)
        wj(self.job.dir / '快照' / f'{old}_建好时.json', {})
        self.assertEqual(self.data()['review_need'], old)
        self.assertEqual(self.req('/api/review/rebuild', {}, page_=False)[0], 403)
        self.ok('/api/review/rebuild'); s = self.wait_done()
        me = [m for m in s['messages'] if m['role'] == 'me'][-1]; self.assertEqual(me['text'], W.ASK_REBUILD); self.assertEqual(self.last_ai(s)['state'], '完成')
        cfg['review_timeline'] = '审核线_v3'; wj(self.job.dir / 'job.json', cfg); self.assertEqual(self.data()['review_need'], '')        # AI 建好新的：提示自己没了

    def test_recut_aroll_is_told(self):
        """审核线做好后又在口播精剪里改了、保存了新主线：页面数据说“口播重剪过了”和新主线名，“让 AI 重建”说的是重剪那句话；没重剪时没有。"""
        cfg = rj(self.job.dir / 'job.json'); a = self.tmp / '口播_AI剪辑'; (a / '交付').mkdir(parents=True)
        cfg.update(aroll=str(a), main_timeline='v1_主线_旧', review_timeline=cfg.get('review_timeline') or 'v1_主线_旧_卡点审核'); wj(self.job.dir / 'job.json', cfg)
        (a / '交付' / 'v1_主线_旧.srt').write_text('1', encoding='utf-8'); self.assertEqual(self.data()['recut'], '')
        code, out = self.req('/api/review/rebuild', {}); self.assertFalse(out['ok'])                         # 没重剪、审核线也在：不用重建
        time.sleep(0.05); (a / '交付' / 'v1_主线_新.srt').write_text('2', encoding='utf-8'); os.utime(a / '交付' / 'v1_主线_新.srt', (time.time() + 5, time.time() + 5))
        self.assertEqual(self.data()['recut'], 'v1_主线_新')
        self.ok('/api/review/rebuild'); s = self.wait_done(); self.assertEqual([m for m in s['messages'] if m['role'] == 'me'][-1]['text'], W.ASK_RECUT)
        self.assertEqual(chat.gate(W.ASK_RECUT), [])

    def test_navbar_entry(self):
        """章节导航条入口：没有→“添加”（AI 只出文字初稿）；有文字初稿→“确认文字，出导航条”；出过条→只有状态。状态不对的按钮点了没用。"""
        nav = self.job.dir / '导航' / 'project.json'
        if nav.exists(): nav.unlink()
        self.assertEqual(self.data()['navbar'], {'state': 'none', 'n': 0})
        self.assertFalse(self.req('/api/nav/render', {})[1]['ok']); self.assertEqual(self.req('/api/nav/add', {}, page_=False)[0], 403)
        self.ok('/api/nav/add'); s = self.wait_done(); self.assertEqual([m for m in s['messages'] if m['role'] == 'me'][-1]['text'], W.ASK_NAV)
        wj(nav, {'segments': [{'chapter': 'a', 'title': '开头', 'label': '开头', 'start': 0, 'end': 10}, {'chapter': 'b', 'title': '收尾', 'label': '收尾', 'start': 10, 'end': 30}]})
        self.assertEqual(self.data()['navbar'], {'state': 'draft', 'n': 2}); self.assertFalse(self.req('/api/nav/add', {})[1]['ok'])
        tid = self.ok('/api/nav/render')['task']                             # 2026-12-01 起出条是长活：开“出章节导航条”子任务
        t0 = time.time()
        while self.srv.tasks.get(tid).chat.busy() and time.time() - t0 < 30: time.sleep(0.2)
        me = [m for m in self.srv.tasks.get(tid).chat.load()['messages'] if m['role'] == 'me'][-1]; self.assertIn(W.ASK_NAV_RENDER, me['sent'])
        self.srv.tasks.get(tid).edit(lambda m: m.update(state='做完'))
        f = self.job.dir / '合成' / '导航' / '导航整帧.mov'; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b'x')
        self.assertEqual(self.data()['navbar'], {'state': 'made', 'n': 2}); self.assertFalse(self.req('/api/nav/render', {})[1]['ok'])

    def test_ai_is_told_what_timeline_means(self):
        """两处固定提示（对话侧栏、提交 AI）都写明：用户说“时间线”“导航条”“章节条”“进度条”指章节导航条，并给做法和命令。"""
        self.say('把时间线加上'); sysp = ' '.join(self.runs()[-1]['argv'])
        bg = engine.prompt(self.job, 'claude', '清单')
        for text in (sysp, bg):
            if text is sysp: self.assertIn('先现查再答', text)          # 问进度先现查（对话侧栏）
            for w in ('“时间线”', '“导航条”', '“章节条”', '“进度条”', '章节导航条', '不是达芬奇里的时间线', 'nav-draft', 'navigation.py', 'chapters/SKILL.md', ' nav '):
                self.assertIn(w, text)

    def test_fixed_asks_are_not_gated(self):
        """程序替用户说的三句固定的话不能被“只认页面上点的”那道拦住（措辞里不带导出、发布、定稿）。"""
        for t in (W.ASK_REBUILD, W.ASK_NAV, W.ASK_NAV_RENDER): self.assertEqual(chat.gate(t), [], t)

    def test_gate_lets_work_requests_through(self):
        """“只认页面上点的”那道不误拦干活的话（实测：让 AI“把发布文案做完”被当成要发布拦下了）；真要发布、定稿、导出的照旧拦。"""
        for t in ('接着把初稿剩下的做完：封面和发布文案', '发布栏的简介帮我改短一点', '把定稿后的标题改一下', '发布文案里加一个标签', '发布时间改到明天'):
            self.assertEqual(chat.gate(t), [], t)
        for t, kind in (('发布吧', 'publish'), ('帮我发布到各平台', 'publish'), ('直接发布', 'publish'), ('存到蚁小二草稿', 'publish'), ('定稿', 'settle'), ('帮我定稿吧', 'settle'), ('导出吧', 'export')):
            self.assertEqual([g[0] for g in chat.gate(t)], [kind], t)

    def test_page_has_the_entries(self):
        import urllib.request; html = urllib.request.urlopen(self.base + '/').read().decode()
        for w in ('id="rvbar"', 'id="navadd"', 'id="dvline"', '/api/dv/switch', '/api/review/rebuild', '/api/nav/add', '/api/nav/render', '添加章节导航条', '确认文字，出导航条', '让 AI 重建审核线', '口播重剪过了', '让 AI 按新口播重建审核线'):
            self.assertIn(w, html)


class LiteUpgrade(unittest.TestCase):
    """口播阶段（还没 job.json）起的审片台：AI 初剪途中 init 建了 job.json，之后任何命令来开审片台（review 建好审核线就会开）都不能把正忙的服务停掉——
    实测那样 AI 被当成“你点了停止”，停在建审核线那一步、没做完的全退回。服务等 AI 做完自己换成完整的。"""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pd = self.tmp / '261129 新项目'; (self.pd / '02_制作').mkdir(parents=True); (self.pd / '01_原始素材').mkdir(); wj(self.pd / '项目.json', {'name': self.pd.name})
        self.keep = (W.running, W.ping, W.stop); self.addCleanup(lambda: [setattr(W, k, v) for k, v in zip(('running', 'ping', 'stop'), self.keep)])
        self.stopped = []; W.stop = lambda job: self.stopped.append(1) or True

    def full_job(self):
        d = self.pd / '02_制作' / '自动剪辑'; film(d); return W.open_film(self.pd)

    def test_project_is_renamed_by_the_server_not_the_ai(self):
        """定稿后的改名由审片台在 AI 做完以后自己做：AI 回过话、标题登记好了才改；有了剪辑工程就不自动改；给后台 AI 的话里写明别自己改名、别停审片台。"""
        from thinkcut import board, writing
        job = W.open_film(self.pd); self.assertIsNone(W.due_rename(job))                              # 还没定稿
        d = board.load(job); d.setdefault('settled', {})['写稿'] = {'at': '2026-11-29 20:00:00'}; board.save(job, d) if hasattr(board, 'save') else wj(board.board_file(job), d)
        wj(self.pd / '项目.json', {'name': self.pd.name, 'title': '装修最后那点细节：为什么总做不到位'})
        self.assertIsNone(W.due_rename(job))                                                          # AI 还没回话
        d = rj(board.board_file(job)); d['settled']['写稿']['handled'] = {'at': '2026-11-29 20:01:00', 'note': '开好了'}; wj(board.board_file(job), d)
        pd, new = W.due_rename(job); self.assertEqual(pd, self.pd); self.assertTrue(new.startswith('261129 装修最后那点细节')); self.assertNotIn(':', new); self.assertNotIn('/', new)
        (self.pd.parent / new).mkdir(); self.assertIsNone(W.due_rename(job)); (self.pd.parent / new).rmdir()      # 已有同名的：不改
        self.full_job(); self.assertIsNone(W.due_rename(W.open_film(self.pd)))                         # 有了剪辑工程：不自动改
        import inspect
        src = inspect.getsource(writing.listing); self.assertIn('不要跑 project.py rename', src); self.assertIn('if background else', src)

    def test_busy_lite_server_is_not_stopped(self):
        job = self.full_job(); self.assertFalse(W.lite(job))
        W.running = lambda j: {'port': 1, 'pid': 1, 'url': 'http://127.0.0.1:1/'}
        W.ping = lambda port, timeout=1.0: {'lite': True, 'busy': True, 'prog': W.PROG}
        self.assertEqual(W.start(job), ('http://127.0.0.1:1/', True)); self.assertEqual(self.stopped, [])          # AI 正忙：不停、接着用

    def test_server_upgrades_itself_when_ai_is_done(self):
        lite_job = W.open_film(self.pd); self.assertTrue(W.lite(lite_job))
        class R:
            b = True
            def busy(s): return s.b
        class S: runner, chat = R(), R()
        S.chat.b = False
        self.assertFalse(W.needs_upgrade(lite_job, S))                       # 还没有 job.json：不用换
        self.full_job(); self.assertFalse(W.needs_upgrade(lite_job, S))      # 有了，但 AI 还在干活：等
        S.runner.b = False; self.assertTrue(W.needs_upgrade(lite_job, S))    # AI 做完：换
        self.assertFalse(W.needs_upgrade(W.open_film(self.pd), S))           # 已经是完整的：不用


class Misc(unittest.TestCase):
    def test_claude_may_write_project_after_cd(self):
        """后台 Claude 写文件不按“./”限（2026-11-29 QA：cd 到子文件夹以后写项目里别处被拒）；2026-11-30 起 Write、Edit 整个放行（和本地一样），只拒程序文件夹。"""
        tmp = Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree, tmp, True)
        argv, _ = engine.ENGINES['claude'].command('claude', '话', tmp, None, [tmp, tmp / '02_制作', tmp])
        allow = argv[argv.index('--allowedTools') + 1:argv.index('--disallowedTools')]
        self.assertIn('Write', allow); self.assertIn('Edit', allow); self.assertFalse(any(x.startswith('Edit(') for x in allow))
        deny = argv[argv.index('--disallowedTools') + 1:]
        self.assertIn(f'Edit(/{engine.PROGRAM}/**)', deny)

    def test_folder_goes_into_same_named_empty_folder(self):
        """按路径复制整个文件夹：项目里有同名的空文件夹（新项目自带空的 A roll、B roll）就放进它，不另起“A roll (2)”；已经有东西的照旧另起，不覆盖。"""
        from thinkcut import materials as M, board
        tmp = Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree, tmp, True)
        pd = tmp / '261129 项目'; d = pd / '02_制作' / '自动剪辑'; d.mkdir(parents=True); wj(pd / '项目.json', {'name': pd.name})
        raw = pd / '01_原始素材'; (raw / 'A roll').mkdir(parents=True); (raw / 'A roll' / '.DS_Store').write_bytes(b'x'); (raw / 'B roll').mkdir(); (raw / 'B roll' / '已有.mp4').write_bytes(b'old')
        src = tmp / '来源'; (src / 'A roll').mkdir(parents=True); (src / 'A roll' / '口播.mov').write_bytes(b'a' * 10); (src / 'B roll').mkdir(); (src / 'B roll' / '新.mp4').write_bytes(b'b')
        job = W.open_film(d); self.assertEqual(M.folder(job), raw)
        r = M.add_paths(job, f"{src / 'A roll'}\n{src / 'B roll'}", wait=True); self.assertTrue(r['ok'], r)
        self.assertEqual((raw / 'A roll' / '口播.mov').read_bytes(), b'a' * 10); self.assertFalse((raw / 'A roll (2)').exists())
        self.assertEqual((raw / 'B roll' / '已有.mp4').read_bytes(), b'old'); self.assertTrue((raw / 'B roll (2)' / '新.mp4').exists())      # 有东西的不碰
        self.assertEqual(sorted(x['path'] for x in M.info(job)['files']), ['01_原始素材/A roll', '01_原始素材/B roll (2)'])

    def test_ai_card_does_not_cover_buttons(self):
        """右下角“AI 处理完了”小卡以前盖住文稿栏的“采纳”（实测点不到）：滚动区末尾留出小卡的高度，处理完自己收起。开发版标签放进小字那一行。版本浮层叫“文稿”。"""
        page = (Path(W.__file__).resolve().parents[2] / 'assets' / '审片工作台' / 'index.html').read_text(encoding='utf-8')
        for w in ("--aiact-h", ".pane-scroll::after,.ops::after", "AIDONET=setTimeout", "文稿的版本"): self.assertIn(w, page)
        self.assertNotIn('文案的版本', page)
        chat_page = (Path(W.__file__).resolve().parents[2] / 'assets' / '对话' / '对话.html').read_text(encoding='utf-8')
        self.assertIn("return api(p,b,true)", chat_page)          # 服务重启后对话栏自己换口令再发，不用用户刷新
        from thinkcut import design
        self.assertIn(b't.appendChild(b)', design.DEV_BADGE)

    def test_key_helper_stays_out_of_dock(self):
        """按空格小服务（系统用 Python.app 启动）一上来就设成附属程序：不进程序坞（2026-11-29 实测 lsappinfo：Foreground → UIElement）。"""
        h = W.HELPER; i = h.index('setActivationPolicy_(1)'); self.assertLess(i, h.index('import Quartz')); compile(h, '按空格.py', 'exec')

    def test_init_force_says_review_must_be_rebuilt(self):
        src = (Path(__file__).resolve().parents[1] / 'thinkcut_edit.py').read_text(encoding='utf-8'); self.assertIn('审核线要重建', src)


class NoListenCard(unittest.TestCase):
    """2026-11-29 用户：口播精剪栏顶上“口播初剪｜从头听一遍｜可以”的卡片没用，以后不要。试听、可以两种拦下，改字照旧能发。"""
    def test_koubo_column_refuses_listen_cards(self):
        from thinkcut import board
        tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp, True); job = film(tmp)
        a = tmp / 'a.mp3'; a.write_bytes(b'x')
        for kind in ('试听', '可以'):
            with self.assertRaisesRegex(board.Oops, '口播精剪栏不发'): board.publish(job, '文案', '口播初剪', '从头听一遍', kind, files=[a])
        self.assertEqual([i for i in board.load(job).get('items', []) if i.get('column') == '文案'], [])


if __name__ == '__main__':
    unittest.main()
