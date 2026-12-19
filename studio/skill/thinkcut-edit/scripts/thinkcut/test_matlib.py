# -*- coding: utf-8 -*-
"""往期素材推荐（2026-12-03）离线测试：临时片子文件夹＋临时素材库，words 之后在后台起推荐。
标准项目在后台起 library.py suggest；临时、试验项目不补库、不出推荐。"""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thinkcut import matlib                          # noqa: E402
from thinkcut.common import Job, wj                   # noqa: E402
os.environ['THINKCUT_NO_OPEN'] = '1'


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


class SuggestTests(unittest.TestCase):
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
        wj(cut / 'job.json', {'fps': '30000/1001', 'format': '3:4满屏', 'nav_h': 224, 'frames': 90, 'project': '测试工程', 'title': '测试片', 'review_timeline': 'v1'})
        self.job = Job(cut); self.here = here

    def tearDown(self):
        for p in self.patches: p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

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


if __name__ == '__main__':
    unittest.main()
