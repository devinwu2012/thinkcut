# -*- coding: utf-8 -*-
"""封面栏、动画栏的“开始做封面／开始做动画”（2026-12-01 用户定）离线测试：假的 AI 替身，不碰真项目。
按钮什么时候有（栏目没开始、不在口播阶段）；0.3.2 起点了开子任务（总对话不存档、不换会话，见 test_task.py），总对话忙时也能点；
以前的对话（0.3.1 存的老对话）照样能列出来、只读翻看、只认程序起的名字。"""
import sys, time, unittest, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thinkcut import workbench as W, engine as E, chat as C, board as B     # noqa: E402
from thinkcut import test_chat as TC                                         # noqa: E402  （只拿它的服务和假 AI，不在这里重跑它的用例）

PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 32


class ColStart(TC.ProjectChat):
    for _n in [n for n in dir(TC.ProjectChat) if n.startswith('test_')]: locals()[_n] = None      # 父类的用例 test_chat 里跑过，这里不重跑
    del _n

    def data(self): return self.req('/api/data', page_=False)[1]

    def tearDown(self):
        self.srv.tasks.stop_all(); super().tearDown()

    def test_page_has_buttons_and_history(self):
        with urllib.request.urlopen(self.base + '/') as r: html = r.read().decode()
        for k in ('function startHtml', "['封面','动画']", '/api/col/start', 'colstart', 'id="tcHist"', '/api/chat/archives', '回到现在的对话', '开一个子任务'): self.assertIn(k, html)

    def test_button_only_while_column_not_started(self):
        d = self.data(); self.assertEqual(d['ai_busy'], '')
        for c in ('封面', '动画'): self.assertTrue(d['board']['ucols'][c]['off'], f'{c}栏还没开始：页面放按钮')
        p = self.tmp / 'a.png'; p.write_bytes(PNG); B.publish(self.job, '封面', '封面', '选一个', '多选一', [p, p])
        self.assertFalse(self.data()['board']['ucols']['封面']['off'], '有了内容就不再是“未开始”')
        code, out = self.req('/api/col/start', {'column': '封面'}); self.assertFalse(out['ok']); self.assertIn('已经开始了', out['error'])
        code, out = self.req('/api/col/start', {'column': '发布'}); self.assertFalse(out['ok']); self.assertIn('没有“开始”按钮', out['error'])
        self.assertEqual(self.state()['messages'], [], '没开成的不动对话')

    def test_busy_main_chat_still_starts(self):
        """总对话正在回复时也能点“开始做封面”：开的是子任务，和总对话同时跑。"""
        E.choose('codex'); self.ok('/api/chat/send', {'text': '慢慢看'})
        t = time.time()
        while time.time() - t < 20 and not self.state()['busy']: time.sleep(0.1)
        self.assertEqual(self.data()['ai_busy'], '')
        out = self.ok('/api/col/start', {'column': '封面'}); self.assertIn('task', out)
        self.assertTrue(self.state()['busy'], '总对话没被打断'); self.ok('/api/chat/stop'); self.srv.tasks.stop_all()

    def test_old_archives_still_readable(self):
        """0.3.1 存下的老对话：“以前的对话”里照样列出来、只读翻看、只认程序起的名字。"""
        a = self.srv.chat.arch_dir(); a.mkdir(parents=True)
        (a / '261201-101010-abcdef.json').write_text('{"title": "动画", "started": "2026-12-01 10:00:00", "ended": "2026-12-01 10:10:10", "messages": [{"id": "1", "role": "me", "text": "旧的"}]}', encoding='utf-8')
        got = self.req('/api/chat/archives', page_=False)[1]['archives']; self.assertEqual([(x['title'], x['n']) for x in got], [('动画', 1)])
        self.assertEqual(self.req('/api/chat/archive?id=261201-101010-abcdef', page_=False)[1]['messages'][0]['text'], '旧的')
        code, out = self.req('/api/chat/archive?id=..%2F' + urllib.parse.quote('对话'), page_=False); self.assertEqual(code, 404, '只认程序起的名字')


class Prompts(unittest.TestCase):
    def test_prompts_avoid_gates(self):
        from thinkcut.test_board import project
        import tempfile
        pd, job, _ = project(Path(tempfile.mkdtemp()))
        for c in W.START_COLS:
            t = W.ask_start(job, c); self.assertEqual(C.gate(t), [], c)
            self.assertNotRegex(t.replace('定稿', ''), '导出')


if __name__ == '__main__':
    unittest.main()
