# -*- coding: utf-8 -*-
"""我的经验（2026-11-30）在审片台、首页、后台 AI 提示里的测试：审片台“复盘”读候选、逐条采纳（只收页面的）、复盘那句话不被对话闸拦；
采纳以后提交 AI 和对话侧栏的提示里都带上经验；首页“我的经验”列出、加、停用、删（能恢复）、导入导出。
配置档和用户配置档都放临时文件夹，不碰真的。  cd studio/skill/thinkcut-edit/scripts && python3 -m unittest thinkcut.test_experience"""
import json, os, shutil, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock

_T = Path(tempfile.mkdtemp(prefix='经验审片台测试_')).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parents[5] / 'bin'))
import make_test_profile  # noqa: E402
os.environ['THINKCUT_PROFILES'] = str(make_test_profile.make(_T / 'profiles'))
os.environ['THINKCUT_USER_PROFILES'] = os.environ['THINKCUT_PROFILES']
os.environ['THINKCUT_NO_OPEN'] = '1'; os.environ.setdefault('THINKCUT_NO_KEYCHAIN', '1'); os.environ.setdefault('THINKCUT_AI_PATH', '')
os.environ.pop('THINKCUT_IP', None)
from thinkcut import workbench as W, home as HM, engine as E, chat as C  # noqa: E402
from thinkcut.test_workbench import FakeDV  # noqa: E402
from thinkcut.test_board import project  # noqa: E402
import thinkcut_experience as X  # noqa: E402

IP = '测试IP'
CANDS = {'items': [{'kind': '偏好', 'cat': '字幕', 'text': '字幕一行不超过 14 个字', 'why': '用户：“太长了”'},
                   {'kind': '程序问题', 'cat': '其他', 'text': '复盘按钮点了没反应', 'why': ''}]}


def tearDownModule(): shutil.rmtree(_T, ignore_errors=True)


class Review(unittest.TestCase):
    def setUp(self):
        if X.path(IP).exists(): X.path(IP).unlink()
        self.tmp = Path(tempfile.mkdtemp(dir=_T)); self.pd, self.job, _ = project(self.tmp)
        self.srv = W.make_server(self.job, 0, FakeDV()); self.base = f'http://127.0.0.1:{self.srv.server_address[1]}'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self): self.srv.shutdown(); self.srv.server_close()

    def req(self, p, body=None, page=True):
        h = {'Content-Type': 'application/json', **({'Origin': self.base, 'Sec-Fetch-Site': 'same-origin', 'Cookie': W.cookie_header(self.base)} if page else {})}
        q = urllib.request.Request(self.base + p, json.dumps(body).encode() if body is not None else None, h)
        try:
            with urllib.request.urlopen(q, timeout=20) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

    def test_review_adopt_then_prompts_carry_it(self):
        c, d = self.req('/api/data'); L = d['lesson']
        self.assertEqual((L['ip'], L['items'], L['enabled'], L['published']), (IP, [], 0, False))
        v0 = d['version']; X.review_write(self.pd, CANDS)
        c, d = self.req('/api/data'); self.assertNotEqual(d['version'], v0, 'AI 交了候选：页面版本变了，会重画'); self.assertEqual(len(d['lesson']['items']), 2)
        c, r = self.req('/api/lesson/decide', {'id': 'C1', 'action': 'adopt'}, page=False); self.assertEqual(c, 403, '命令行、AI 不能替用户采纳')
        c, r = self.req('/api/lesson/decide', {'id': 'C1', 'action': 'adopt'}); self.assertTrue(r['ok'], r); self.assertIn('我的经验', r['msg'])
        c, r = self.req('/api/lesson/decide', {'id': 'C1', 'action': 'adopt'}); self.assertFalse(r['ok']); self.assertIn('定过', r['error'])
        self.assertEqual(X.enabled(IP)[0]['text'], '字幕一行不超过 14 个字')
        c, r = self.req('/api/lesson/later', {}); self.assertTrue(r['ok']); self.assertTrue(self.req('/api/data')[1]['lesson']['prompted'])
        # 下一轮：提交 AI、对话侧栏的提示里都带上
        self.assertIn('[字幕] 字幕一行不超过 14 个字', E.prompt(self.job, 'claude', '清单'))
        system, _ = C.for_project(self.job).prompt('claude', '你好', [])
        self.assertIn('[字幕] 字幕一行不超过 14 个字', system); self.assertIn('冲突时以这些经验为准', system)

    def test_resumed_chat_gets_changed_experience_in_message(self):
        c = C.for_project(self.job)
        _, said = c.prompt('claude', '第一句', []); self.assertNotIn('经验刚更新', said, '新会话：经验在系统提示里')
        c.sessions.put('claude', 'S1')
        _, said = c.prompt('claude', '第二句', []); self.assertNotIn('经验刚更新', said, '没变：不重复'); self.assertNotIn('固定规矩以下面', said)
        c2 = C.for_project(self.job); c2.sessions.put('claude', 'S1')  # 服务重启后接着旧会话：不知道它看到的是哪版规矩，整段补一次（2026-12-02）
        said = c2.prompt('claude', '重启后', [])[1]; self.assertIn('固定规矩以下面这一版为准', said); self.assertIn('重新判断', said)
        _, said = c.prompt('claude', '第三句', []); self.assertNotIn('固定规矩以下面', said)
        X.add(IP, '片头不放 logo', '动画')
        _, said = c.prompt('claude', '第四句', [])                  # 接着的会话只认第一轮的系统提示：变了就在这句话里补新规矩整段
        self.assertIn('固定规矩以下面这一版为准', said); self.assertIn('[动画] 片头不放 logo', said)
        said = c.prompt('claude', '第五句', [])[1]; self.assertNotIn('经验刚更新', said); self.assertNotIn('固定规矩以下面', said)

    def test_review_words_pass_chat_gate(self):
        t = W.ask_review(self.job)
        self.assertEqual(C.gate(t), [], '复盘那句话不能被“导出、发布、定稿”的闸拦下')
        self.assertIn('review-write', t); self.assertIn(str(self.pd), t); self.assertIn('反馈记录.md', t)

    def test_page_has_review_entry(self):
        page = urllib.request.urlopen(self.base + '/').read().decode()
        for k in ('id="lsnpop"', '/api/lesson/decide', '改一下再采纳', '/api/lesson/start'): self.assertIn(k, page)


class HomeExp(unittest.TestCase):
    def setUp(self):
        if X.path(IP).exists(): X.path(IP).unlink()
        self.root = Path(tempfile.mkdtemp(dir=_T)) / '片子'; self.root.mkdir(); (self.root / 'finish').mkdir()
        self.srv = HM.make_server(self.root, 0, [0]); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self): self.srv.shutdown(); self.srv.server_close()

    def req(self, path, body=None, page=True):
        h = {'Content-Type': 'application/json', **({'Origin': f'http://127.0.0.1:{self.port}', 'Cookie': HM.cookie_header(self.port)} if page else {})}
        q = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}', None if body is None else json.dumps(body).encode(), h)
        try:
            with urllib.request.urlopen(q, timeout=20) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

    def test_list_add_disable_delete_import_export(self):
        c, r = self.req('/api/exp'); self.assertEqual((r['ip'], r['items']), (IP, []))
        c, r = self.req('/api/exp/add', {'text': '片尾不放引导语', 'cat': '文案'}, page=False); self.assertEqual(c, 403)
        c, r = self.req('/api/exp/add', {'text': '片尾不放引导语', 'cat': '文案'}); self.assertTrue(r['ok'], r)
        c, r = self.req('/api/exp/edit', {'id': 'E001', 'state': '停用'}); self.assertEqual(r['item']['state'], '停用')
        c, r = self.req('/api/exp/edit', {'id': 'E001', 'text': '片尾只放一句引导语', 'cat': '文案', 'state': '启用'}); self.assertEqual(r['item']['text'], '片尾只放一句引导语')
        c, r = self.req('/api/exp/edit', {'id': 'E001', 'state': '已删'}); self.assertEqual(X.enabled(IP), [])
        c, r = self.req('/api/exp/edit', {'id': 'E001', 'state': '启用'}); self.assertEqual(len(X.enabled(IP)), 1, '恢复')
        c, r = self.req('/api/exp/edit', {'id': 'E001', 'ip': '别的IP', 'state': '停用'}); self.assertFalse(r['ok'], '首页已经切到别的 IP：不改')
        c, r = self.req('/api/exp/import', {'text': '## E009 字幕 · 启用\n字幕用冬青黑体\n', 'name': '朋友'}); self.assertEqual((r['added'], r['skipped']), (1, 0))
        with mock.patch.object(HM.subprocess, 'run') as run:
            c, r = self.req('/api/exp/export', {}); self.assertTrue(r['ok'], r)
        self.assertTrue(Path(r['file']).is_file()); self.assertEqual(run.call_args[0][0][:2], ['open', '-R'])
        page = urllib.request.urlopen(f'http://127.0.0.1:{self.port}/').read().decode(); self.assertIn('我的经验…', page)


if __name__ == '__main__':
    unittest.main()
