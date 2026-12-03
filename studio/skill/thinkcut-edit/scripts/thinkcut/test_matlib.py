# -*- coding: utf-8 -*-
"""审片台“素材库”面板（2026-12-03）离线测试：临时片子文件夹＋临时素材库，起审片台服务走一遍接口。
搜得到别期的素材和封面；缩略图、看原片只给素材库里登记过的文件；没有页面 cookie 一律不给；“重新找”写出 往期素材推荐.json；页面有按钮和面板。"""
import json, os, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thinkcut import matlib, workbench as W          # noqa: E402
from thinkcut.common import Job, wj                   # noqa: E402
os.environ['THINKCUT_NO_OPEN'] = '1'

ASSETS = Path(__file__).resolve().parents[2] / 'assets'


def video(path, color='white'):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color={color}:s=64x112:r=10', '-t', '2', '-pix_fmt', 'yuv420p', str(path)], check=True, stdin=subprocess.DEVNULL)


def project(root, name, files, title=None, cover=False):
    d = root / name; raw = d / '01_原始素材'
    items = []
    for rel, content, note in files:
        video(raw / 'B roll' / rel)
        items.append({'category': 'B roll', 'content': content, 'purpose': '测试', 'path': f'01_原始素材/B roll/{rel}', '说明': note})
    wj(raw / '素材清单.json', {'schema_version': 1, 'items': items})
    if cover:
        (d / '03_成片' / '封面').mkdir(parents=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=red:s=60x80', '-frames:v', '1', str(d / '03_成片' / '封面' / '封面_3x4_aa.jpg')], check=True)
        wj(d / '项目.json', {'title': title or name, 'cover_main': '水电这四件事'})
    return d


class LibraryPanelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); root = self.tmp / '片子'; self.index = self.tmp / '索引'
        project(root, '000001 往期', [('变压器箱开盖环绕_集中放置_01.mov', '变压器箱开盖环绕', '仰拍开着盖的变压器箱，吊顶检修口旁')], title='水电阶段', cover=True)
        here = project(root, '000002 这一期', [('地漏芯老化_展示_01.mov', '地漏芯老化', '手拿老化地漏芯')])
        cut = here / '02_制作' / '自动剪辑'
        wj(cut / '分镜.json', {'shots': [{'id': 'R01', 'kind': 'B', 'a': 0, 'b': 3}]})
        wj(cut / '口播字时间.json', {'tokens': [{'c': c, 't0': i * 0.1, 't1': i * 0.1 + 0.05} for i, c in enumerate('灯带的变压器塞在检修口里')]})
        catalog, _, _ = matlib._lib()
        self.patches = [patch.object(catalog, 'INDEX_DIR', self.index), patch.object(catalog, 'VIDEOS_ROOT', root)]
        for p in self.patches: p.start()
        catalog.build(root=root, index_dir=self.index, log=lambda *_: None)
        matlib._state.update(last=time.time(), note='', refreshing=False, suggesting=False)
        wj(cut / 'job.json', {'fps': '30000/1001', 'format': '3:4满屏', 'nav_h': 224, 'frames': 90, 'project': '测试工程', 'title': '测试片', 'review_timeline': 'v1'})
        self.job = Job(cut); self.here = here
        self.srv = W.make_server(self.job, 0, None); self.base = f'http://127.0.0.1:{self.srv.server_address[1]}'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close()
        for p in self.patches: p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def get(self, p, cookie=True, raw=False):
        q = urllib.request.Request(self.base + p, headers={'Cookie': W.cookie_header(self.base)} if cookie else {})
        try:
            with urllib.request.urlopen(q) as r: b = r.read(); return r.status, (b, r.headers['Content-Type']) if raw else json.loads(b)
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

    def post(self, p, body=None):
        h = {'Content-Type': 'application/json', 'Origin': self.base, 'Sec-Fetch-Site': 'same-origin', 'Cookie': W.cookie_header(self.base), 'X-Shenpian-Token': W.TOKEN}
        with urllib.request.urlopen(urllib.request.Request(self.base + p, json.dumps(body or {}).encode(), h)) as r: return json.loads(r.read())

    def test_search_thumb_and_media(self):
        code, out = self.get('/api/library/find?q=' + urllib.parse.quote('变压器检修口'))
        self.assertEqual(code, 200); self.assertTrue(out['ok'])
        first = out['items'][0]
        self.assertEqual((first['project'], first['cat'], first['mine']), ('000001 往期', 'B roll', False))
        code, (img, kind) = self.get('/api/library/thumb?id=' + first['id'], raw=True)
        self.assertEqual((code, kind), (200, 'image/jpeg')); self.assertTrue(img.startswith(b'\xff\xd8'))
        code, (body, kind) = self.get('/api/library/media?id=' + first['id'], raw=True)
        self.assertEqual(code, 200); self.assertEqual(body, Path(first['path']).read_bytes())
        _, cov = self.get('/api/library/find?q=' + urllib.parse.quote('水电') + '&cat=' + urllib.parse.quote('封面'))
        self.assertEqual([c['cat'] for c in cov['items']], ['封面'])
        _, empty = self.get('/api/library/find?q=' + urllib.parse.quote('开关插座'))
        self.assertEqual(empty['items'], []); self.assertIn('没有合适的', empty['empty'])

    def test_only_page_and_only_library_files(self):
        self.assertEqual(self.get('/api/library/find?q=x', cookie=False)[0], 403)
        self.assertEqual(self.get('/api/library/media?id=0123456789abcdef')[0], 404)
        self.assertEqual(self.get('/api/library/media?id=../../etc/passwd')[0], 404)
        self.assertFalse(self.get('/api/library/find?q=')[1]['ok'])

    def test_suggest_run_writes_file_and_panel_reads_it(self):
        _, out = self.get('/api/library/suggest')
        self.assertEqual(out['rows'], []); self.assertIn('还没找过', out['none'])
        self.assertTrue(self.post('/api/library/suggest')['ok'])
        for _ in range(100):
            if not matlib._state['suggesting']: break
            time.sleep(0.1)
        self.assertTrue((self.here / '02_制作' / '往期素材推荐.json').is_file())
        _, out = self.get('/api/library/suggest')
        self.assertEqual(out['rows'][0]['shots'], ['R01'])
        self.assertEqual(out['rows'][0]['items'][0]['project'], '000001 往期')

    def test_all_tab_leaves_covers_out(self):
        _, out = self.get('/api/library/find?q=' + urllib.parse.quote('水电'))
        self.assertNotIn('封面', {c['cat'] for c in out['items']})

    def test_bad_suggest_file_is_a_hint_not_an_error(self):
        (self.here / '02_制作' / '往期素材推荐.json').write_text('{"推荐": [{"没有口播": 1}]}', encoding='utf-8')
        code, out = self.get('/api/library/suggest')
        self.assertEqual((code, out['ok'], out['rows']), (200, True, [])); self.assertIn('读不了', out['none'])

    def test_after_words_runs_in_background_only_for_real_projects(self):
        calls = []
        target = matlib.after_words(self.job, say=lambda *_: None, spawn=lambda cmd, **kw: calls.append((cmd, kw)))
        self.assertEqual(target, self.here.resolve() / '02_制作' / '往期素材推荐.json')
        self.assertEqual(calls[0][0][-2:], ['suggest', str(self.here.resolve())]); self.assertTrue(calls[0][1]['start_new_session'])
        # 不在放片子的文件夹里的项目（临时、试验）：不补库、不出推荐
        outside = self.tmp / '别处' / '000009 临时'
        shutil.copytree(self.here, outside)
        job = Job(outside / '02_制作' / '自动剪辑')
        self.assertEqual(matlib._root(job), (None, outside.resolve()))
        self.assertIsNone(matlib.after_words(job, say=lambda *_: None, spawn=lambda *a, **k: calls.append(a)))
        self.assertEqual(len(calls), 1)
        with self.assertRaisesRegex(matlib.Oops, '不在放片子的文件夹里'):
            matlib.suggest_run(job)

    def test_page_has_button_panel_and_chat_draft(self):
        page = (ASSETS / '审片工作台' / 'index.html').read_text(encoding='utf-8')
        for key in ('id="libBtn"', 'id="libpan"', '/api/library/find', '/api/library/suggest', 'window.tcChat.draft'):
            self.assertIn(key, page)
        self.assertIn('draft:t=>', (ASSETS / '对话' / '对话.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
