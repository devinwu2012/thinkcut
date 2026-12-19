# -*- coding: utf-8 -*-
"""达芬奇里只留主线和审核线（2026-11-28）离线测试：替身达芬奇，不连真的。"""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import davinci_timelines as T      # noqa: E402


class TL:
    def __init__(s, name, fail=False): s.name, s.fail, s.set = name, fail, {'timelineResolutionWidth': '2160', 'timelineResolutionHeight': '2880', 'timelineInputResMismatchBehavior': 'scaleToCrop'}
    def GetName(s): return s.name
    def SetName(s, n): s.name = n; return True
    def GetSetting(s, k): return s.set.get(k)
    def Export(s, path, kind):
        if s.fail: return False
        Path(path).write_text('drt:' + s.name); return True


class Folder:
    def __init__(s, name): s.name = name
    def GetName(s): return s.name


class Pool:
    def __init__(s, p): s.p = p
    def GetCurrentFolder(s): return s.p.folder
    def SetCurrentFolder(s, f): s.p.folder = f; return True
    def GetRootFolder(s): return s.p.root
    def DeleteTimelines(s, ts): s.p.tls = [t for t in s.p.tls if t not in ts]; return True
    def ImportTimelineFromFile(s, path, opts): t = TL(opts['timelineName']); s.p.tls.append(t); return t


class Proj:
    def __init__(s, names, fail=()): s.tls = [TL(n, n in fail) for n in names]; s.cur = None; s.root = Folder('Master'); s.folder = s.root
    def GetCurrentTimeline(s): return s.cur
    def go(s, name): s.cur = next(t for t in s.tls if t.GetName() == name); return s
    def GetTimelineCount(s): return len(s.tls)
    def GetTimelineByIndex(s, i): return s.tls[i - 1]
    def SetCurrentTimeline(s, t): s.cur = t; return True
    def GetMediaPool(s): return Pool(s)
    def names(s): return [t.GetName() for t in s.tls]


class R: EXPORT_DRT = 'drt'


NAMES = ['片_无字幕_6a39b997c2b8', '片_主线_1114-2133_6a39', '审核线_v1', '审核线_v2', '片_无字幕_e67a8f7f0896', '片_主线_1127-1211_e67a',
         '片_主线_1127-1211_e67a_修音', '片_主线_1127-1211_e67a_archived_v01', '我自己的线']


class Retire(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()) / '旧时间线'

    def test_review_keeps_main_and_review_only(self):
        p = Proj(NAMES)
        gone = T.retire(R, p, ['审核线_v2', '片_主线_1127-1211_e67a'], self.d, known={'审核线_v1', '审核线_v2'}, say=lambda *_: None)
        self.assertEqual(p.names(), ['审核线_v2', '片_主线_1127-1211_e67a', '我自己的线'])          # 用户自建的不动
        self.assertEqual(len(gone), 6)
        drts = sorted(x.name for x in self.d.glob('*.drt')); self.assertEqual(len(drts), 6)          # 每条先导出备份
        rec = json.loads((self.d / T.RECORD).read_text(encoding='utf-8'))
        self.assertIn('片_主线_1114-2133_6a39', rec['base'])                                        # 旧主线记了画幅，下一版沿用
        self.assertEqual(T.last_main_format(self.d)['settings']['timelineResolutionWidth'], '2160')

    def test_export_failure_keeps_timeline(self):
        p = Proj(['片_主线_1127-1211_e67a', '审核线_v1'], fail={'审核线_v1'}); said = []
        self.assertEqual(T.retire(R, p, ['片_主线_1127-1211_e67a'], self.d, known={'审核线_v1'}, say=said.append), [])
        self.assertIn('审核线_v1', p.names()); self.assertTrue(said)

    def test_classification(self):
        for n in ('x_主线_1127-1211_e67a', 'x_无字幕_e67a8f7f0896', 'x_主线_1127-1211_e67a_未完成_abcdef', 'v4_口播_修音', 'B-roll历史_1', '审片_v4_1128', 'x_卡点审核_建线中'):
            self.assertTrue(T.is_mine(n), n)
        self.assertTrue(T.is_mine('孤儿_archived_v03', names={'孤儿_archived_v03'}))                 # 原线已经没了的 MCP 备份也算
        self.assertFalse(T.is_mine('我的线_archived_v01', names={'我的线', '我的线_archived_v01'}))   # 用户线的备份不动
        for n in ('我自己的线', '主线改名了', '审核线_v1'): self.assertFalse(T.is_mine(n), n)          # 改过名、没记录的审核线不认
        self.assertTrue(T.is_mine('审核线_v1', known={'审核线_v1'}))

    def test_short_names_and_old_names_both_recognized(self):
        """2026-12-01 起名字短（用户：“时间线起名字尽量写清楚是改了什么或者是做什么的前提下，尽量名字短一些”），老项目里的老名字照样认。"""
        for n in ('v4_主线_1201-2111', 'v4_主线_1201-211130', 'v4_主线_1130-2111_4088', 'v4_主线_1201-2111_未完成_abcdef'):
            self.assertTrue(T.is_mine(n), n)
        for n in ('v4_主线_1201-2111', 'v4_主线_1201-211130', 'v4_主线_1130-2111_4088'): self.assertTrue(T.MAIN.search(n), n)
        self.assertEqual(T.short('v4_主线_1201-2111', '修音'), 'v4_修音_1201-2111')
        self.assertEqual(T.short('v4_主线_1130-2111_4088', '审核'), 'v4_审核_1130-2111')         # 老主线：派生线也去掉哈希
        self.assertIsNone(T.short('我自己的主线', '修音'))
        for n in ('v4_修音_1201-2111', 'v4_审核_1201-2111', 'v4_主线_1130-2111_4088_修音', 'v4_主线_1130-2111_4088_卡点审核'):
            self.assertTrue(T.is_mine(n), n)
        self.assertFalse(T.is_mine('v4_审核线_导航新外观_1130'))                                   # AI 自己起名的审核线靠记录认

    def test_restore_main(self):
        p = Proj(NAMES[:2]); T.retire(R, p, [], self.d, say=lambda *_: None); self.assertEqual(p.names(), [])
        t = T.restore(p, '片_主线_1114-2133_6a39', self.d); self.assertEqual(t.GetName(), '片_主线_1114-2133_6a39')
        self.assertIs(T.restore(p, '片_主线_1114-2133_6a39', self.d), t); self.assertIsNone(T.restore(p, '没有这条', self.d))

    def test_folder_in_project(self):
        root = Path(tempfile.mkdtemp()); (root / '项目.json').write_text('{}'); (root / '02_制作' / '自动剪辑').mkdir(parents=True)
        self.assertEqual(T.folder(root / '02_制作' / '自动剪辑'), root.resolve() / '02_制作' / T.FOLDER)

    def test_review_code_keeps_main(self):
        src = (Path(__file__).resolve().parents[1] / 'studio/skill/thinkcut-edit/scripts/thinkcut/resolve.py').read_text(encoding='utf-8')
        self.assertIn("retire(job, r, p, [name, job['main_timeline']])", src)                      # 主线不收：花字、B-roll 记录靠它里面的片段编号



if __name__ == '__main__':
    unittest.main()
