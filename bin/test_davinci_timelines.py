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



class TidyAfterAI(unittest.TestCase):
    """后台 AI 每做完一轮收一次（2026-11-30 261114：对话里的 AI 用 MCP 放导航条，留下 _archived_v02、_v03 两条备份，用户停在 v02 上看）。"""
    MAIN, POLISH = 'v4_主线_1127-1211_e67a', 'v4_口播修音'

    def setUp(self):
        self.d = Path(tempfile.mkdtemp()) / '旧时间线'; self.q = lambda *_: None

    def project(self, *extra):
        return Proj([self.MAIN, self.MAIN + '_archived_v02', self.MAIN + '_archived_v03', self.POLISH, '我自己的线', '我自己的线_archived_v01', *extra])

    def test_backups_go_user_lines_stay_and_back_to_review_line(self):
        p = self.project().go(self.MAIN + '_archived_v02'); p.folder = Folder(T.ARCHIVE_BIN)
        out = T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, say=self.q)
        self.assertEqual(p.names(), [self.MAIN, self.POLISH, '我自己的线', '我自己的线_archived_v01'])    # 用户的线和它的备份都不动
        self.assertEqual((out['gone'], out['backups']), ([self.MAIN + '_archived_v02', self.MAIN + '_archived_v03'], 2))
        self.assertEqual(len(list(self.d.glob('*.drt'))), 2)                                               # 先导出 DRT 再删
        self.assertEqual(out['switched'], (self.MAIN + '_archived_v02', self.POLISH)); self.assertEqual(p.cur.GetName(), self.POLISH)   # 停在备份上：切到审核线
        self.assertTrue(out['folder']); self.assertIs(p.folder, p.root)                                    # 媒体池不再停在 MCP 的 Archive 文件夹
        self.assertEqual(T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, say=self.q),
                         {'gone': [], 'backups': 0, 'new': [], 'ask': ['我自己的线', '我自己的线_archived_v01'], 'switched': None, 'folder': False})   # 再收一次：什么都不动

    def test_stays_on_user_line_and_falls_back_to_main(self):
        p = self.project().go('我自己的线')
        out = T.tidy(R, p, [None, self.MAIN], self.d, say=self.q)
        self.assertEqual(p.cur.GetName(), '我自己的线'); self.assertIsNone(out['switched'])                 # 收完切回用户原来看的那条
        self.assertIn(self.POLISH, p.names())                                                             # 不认识的修音线（没记录）不动
        p.go('我自己的线_archived_v01'); out = T.tidy(R, p, [None, self.MAIN], self.d, say=self.q)
        self.assertEqual((p.cur.GetName(), out['gone']), (self.MAIN, []))                                 # 停在（用户线的）备份上：切回主线，备份不删

    def test_new_line_from_mcp_is_retired_same_round(self):
        before = self.project().names(); p = self.project('AI建的对比线').go(self.MAIN)
        out = T.tidy(R, p, [None, self.MAIN], self.d, before=before, by_ai=True, say=self.q)
        self.assertEqual(out['new'], ['AI建的对比线']); self.assertIn('AI建的对比线', out['gone'])          # 2026-12-01：当轮就收（以前下次再收）
        self.assertNotIn('AI建的对比线', p.names()); self.assertNotIn('AI建的对比线', out['ask'])
        self.assertTrue(any('AI建的对比线' in x.name for x in self.d.glob('*.drt')))                         # 先导出 DRT
        self.assertIn('AI建的对比线', T.load(self.d)['mine'])

    def test_renamed_old_main_kept_as_backup_is_retired_same_round(self):
        """AI 把旧主线改名“…_1130留底”、复制一条接着用原名（261114 v4_带B-roll导航_1130留底）：留底那条当轮收。"""
        before = [self.MAIN, self.POLISH]; p = Proj([self.MAIN, 'v4_带B-roll导航_1130留底', self.POLISH]).go(self.MAIN)
        out = T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, before=before, by_ai=True, say=self.q)
        self.assertEqual(p.names(), [self.MAIN, self.POLISH]); self.assertEqual(out['new'], ['v4_带B-roll导航_1130留底'])

    def test_renamed_main_without_replacement_is_asked_not_retired(self):
        """主线被改了名、没有同名的新主线：新出现的那条可能就是主线本身，不收，问用户。"""
        p = Proj(['v4_改名的主线', self.POLISH])
        out = T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, before=[self.MAIN, self.POLISH], by_ai=True, say=self.q)
        self.assertEqual((out['gone'], out['new'], out['ask']), ([], [], ['v4_改名的主线'])); self.assertIn('v4_改名的主线', p.names())

    def test_unknown_lines_are_asked_not_deleted(self):
        p = self.project()
        out = T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, say=self.q)
        self.assertEqual(out['ask'], ['我自己的线', '我自己的线_archived_v01'])
        self.assertIn('我自己的线', p.names()); self.assertEqual(T.asking(self.d), out['ask'])               # 记进记录，审片台页面读这份

    def test_keep_means_never_ask_again(self):
        p = self.project(); T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, say=self.q)
        T.keep_user(self.d, ['我自己的线', '我自己的线_archived_v01'])
        self.assertEqual(T.asking(self.d), []); self.assertEqual(T.load(self.d)['user_keep'], ['我自己的线', '我自己的线_archived_v01'])
        out = T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, say=self.q)
        self.assertEqual(out['ask'], []); self.assertIn('我自己的线', p.names())
        self.assertEqual(T.unkeep_user(self.d, ['我自己的线', '没有这条']), ['我自己的线'])          # 撤销“留着”（2026-12-03）：回到要问的名单
        self.assertEqual(T.asking(self.d), ['我自己的线']); self.assertEqual(T.load(self.d)['user_keep'], ['我自己的线_archived_v01'])
        self.assertEqual(T.unkeep_user(self.d, ['我自己的线']), [])

    def test_drop_exports_drt_then_deletes(self):
        p = self.project('不认识的线').go('不认识的线')
        T.tidy(R, p, [self.POLISH, self.MAIN], self.d, known={self.POLISH}, say=self.q)
        gone = T.drop(R, p, [self.POLISH, self.MAIN], self.d, ['不认识的线', self.MAIN], say=self.q)
        self.assertEqual(gone, ['不认识的线']); self.assertIn(self.MAIN, p.names())                          # 主线就算传进来也不动
        self.assertNotIn('不认识的线', p.names()); self.assertNotIn('不认识的线', T.asking(self.d))
        drt = [x for x in self.d.glob('*.drt') if '不认识的线' in x.name]; self.assertEqual(drt[0].read_text(), 'drt:不认识的线')
        self.assertTrue(any(r['name'] == '不认识的线' for r in T.load(self.d)['retired']))

    def test_drop_keeps_line_when_drt_fails(self):
        p = Proj([self.MAIN, '导不出的线'], fail={'导不出的线'}); said = []
        self.assertEqual(T.drop(R, p, [None, self.MAIN], self.d, ['导不出的线'], say=said.append), [])
        self.assertIn('导不出的线', p.names()); self.assertTrue(said)

    def test_new_line_without_mcp_or_snapshot_is_users(self):
        before = self.project().names()
        for kw in ({'before': before, 'by_ai': False}, {'before': None, 'by_ai': True}):
            p = self.project('用户刚建的线')
            out = T.tidy(R, p, [None, self.MAIN], self.d, say=self.q, **kw)
            self.assertEqual(out['new'], []); self.assertIn('用户刚建的线', p.names()); self.assertIn('用户刚建的线', out['ask'])   # 拿不准是谁建的：问用户
        self.assertNotIn('用户刚建的线', T.load(self.d)['mine'])

if __name__ == '__main__':
    unittest.main()
