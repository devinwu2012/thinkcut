# -*- coding: utf-8 -*-
"""初稿模式（2026-11-22 用户定“先做出来再改”）的离线测试：不连达芬奇、不真生图、不调豆包。run_tests.sh 会跑。
① 以前等用户确认才能渲染的（草图、样张、标签位置）现在不拦，只列成“初稿·未确认”；硬问题照拦。
② 只留的最终闸：整片导出要带用户在对话里说可以导出的原话（--user-ok，2026-12-06 起不再用审片台网页），没有就不导；原话照记进 export_ok。
③ 占位：机器配音（没有人脸：分镜不留露脸段、不放小圆圈、不用修音）；占位图（分镜写画面描述 → 生成 → 排进去 → status 列出来）。
④ status 报五项初稿做到哪。"""
import contextlib, io, json, os, shutil, stat, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thinkcut import anim as A, beats, draft, guard, overlay, resolve, status      # noqa: E402
from thinkcut.common import Job, rj, wj                                          # noqa: E402
from PIL import Image                                                            # noqa: E402
os.environ['THINKCUT_NO_OPEN'] = '1'

S = Path(__file__).resolve().parents[1] / 'thinkcut_edit.py'
DOC = ('# P1\n\n> 定稿文案\n\n## 标题\n\n旧的标题\n\n## 封面文字\n\n为什么外地\n灯光设计\n\n## 口播正文\n\n### 开头\n我们做过两个外地的灯光设计，'
       '一个武汉的，一个广东的。\n> 这里停一下\n每个项目去了五次左右现场。\n')


def img(p, color=(200, 30, 30)):
    p.parent.mkdir(parents=True, exist_ok=True); Image.new('RGB', (40, 30), color).save(p); return p


def film(d):
    wj(d / 'job.json', {'fps': '30000/1001', 'format': '3:4满屏', 'nav_h': 224, 'frames': 900, 'project': '测试工程', 'title': '测试片', 'review_timeline': 'v1_卡点审核'})
    tok, t = [], 0.0
    for u, x in enumerate(['第一句话说灯', '第二句话说顶', '第三句话收尾']):
        for c in x: tok.append({'u': u, 'c': c, 't0': round(t, 2), 't1': round(t + 0.4, 2)}); t += 0.5
    wj(d / '口播字时间.json', {'note': '', 'fps': '30000/1001', 'tokens': tok})
    wj(d / '导航' / 'project.json', {'segments': [{'chapter': 'q', 'title': '问题：长标题', 'label': '问题', 'start': 0, 'end': 10},
                                                 {'chapter': 'q', 'title': '问题二', 'start': 10, 'end': 15},
                                                 {'chapter': 'why', 'title': '为什么', 'label': '为什么', 'start': 15, 'end': 30.03}]})
    return Job(d)


def project(root):
    """<root>/P1/项目.json、03_成片/P1.md、02_制作/自动剪辑（片子目录）、HF_测 动画工程（S1 场景、S2 关系类）。"""
    pd = root / 'P1'; film_dir = pd / '02_制作' / '自动剪辑'; film_dir.mkdir(parents=True)
    wj(pd / '项目.json', {'schema_version': 1, 'name': 'P1', 'title': '旧的标题', 'description': '', 'tags': [], 'assets': {}, 'targets': []})
    (pd / '03_成片').mkdir(); (pd / '03_成片' / 'P1.md').write_text(DOC, encoding='utf-8')
    job = film(film_dir)
    hf = film_dir / 'HF_测'; (hf / '镜头').mkdir(parents=True)
    for x in ('S1', 'S2'): (hf / '镜头' / f'{x}.html').write_text(f'<div>{x}</div>', encoding='utf-8')
    wj(film_dir / '分镜规格.json', {'anchors': {}, 'shots': [
        {'id': 'S1', 'a': 1, 'b': 3, '工程': 'HF_测', '讲什么': '场景', '口播要点': ['两个外地的灯光设计']},
        {'id': 'S2', 'a': 4, 'b': 6, '工程': 'HF_测', '讲什么': '关系', '口播要点': ['远程改', '实际没改']}]})
    return pd, job, hf


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as o: r = fn(*a, **k)
    return r, o.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.pd, self.job, self.hf = project(self.tmp); self.d = self.job.dir
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)


class RenderGateTests(Base):
    def test_confirmations_no_longer_block_rendering_but_are_listed(self):
        # S2 讲“关系”：以前没选草图连样张都不让出、没点样张“可以”不让整段出片
        self.assertTrue(any('草图' in x for x in A.gate(self.job, self.hf, ['S2'], False)))            # 检查本身没变：还是会列出来
        self.assertTrue(any('没有样张确认' in x for x in A.gate(self.job, self.hf, ['S1'], True)))
        _, out = quiet(A.require, self.job, self.hf, ['S1', 'S2'], True)                              # 现在不停
        self.assertIn('【初稿·未确认】', out); self.assertIn('S2 讲关系', out); self.assertIn('S1 没有样张确认', out)
        hard, soft = A.gate(self.job, self.hf, ['S1', 'S2'], True, split=True)
        self.assertEqual(hard, []); self.assertEqual(len(soft), 3)

    def test_visual_only_and_map(self):
        spec = rj(self.d / '分镜规格.json')
        shot = spec['shots'][0] = {'id': 'S1', '工程': self.hf.name, '画面': '俯视实拍，沿台面接缝移动'}
        wj(self.d / '分镜规格.json', spec)
        quiet(A.require, self.job, self.hf, ['S1'], True)
        shot['画面'] = '地图'
        wj(self.d / '分镜规格.json', spec)
        with self.assertRaisesRegex(SystemExit, '地图'):
            A.require(self.job, self.hf, ['S1'], False)

    def test_failed_assembly_blocks_review_before_resolve(self):
        from unittest.mock import patch
        from thinkcut import resolve
        with patch.object(A, '_assemble', side_effect=SystemExit('短帧')):
            with self.assertRaises(SystemExit):
                A.assemble(self.job)
        with self.assertRaisesRegex(SystemExit, '总装未通过'):
            resolve.review(self.job)
        with patch.object(A, '_assemble', return_value={}):
            A.assemble(self.job)
        self.assertFalse(self.job.p('合成', '总装未通过.txt').exists())

    def test_hard_problems_still_block(self):
        spec = rj(self.d / '分镜规格.json'); spec['shots'][0].pop('口播要点'); spec['shots'][0].pop('画面', None); wj(self.d / '分镜规格.json', spec)
        with self.assertRaisesRegex(SystemExit, '没写口播要点'): A.require(self.job, self.hf, ['S1'], False)
        hard, soft = A.gate(self.job, self.hf, ['S1'], False, split=True)
        self.assertEqual(len(hard), 1); self.assertEqual(soft, [])

    def test_unsure_label_position_is_soft(self):
        wj(self.hf / '标签定位.json', {'灯': {'unsure': True, 'why': '两处都能放'}})
        hard, soft = A.gate(self.job, self.hf, ['S1'], True, split=True)
        self.assertEqual(hard, []); self.assertTrue(any('拿不准' in x for x in soft))


class FakeExport:
    """替身：export 真走到渲染完、写 export_ok 的那一步（达芬奇各层都是假的，文件由“渲染”写出来）。"""
    def __init__(s, out): s.out = out
    def install(s, case):
        out = s.out
        class TL:
            def GetStartFrame(t): return 0
            def GetEndFrame(t): return 900
            def GetMarkInOut(t): return {}
            def ClearMarkInOut(t, k): return True
            def SetMarkInOut(t, *a): return True
            def GetTrackCount(t, k): return 0
        class P:
            def GetRenderCodecs(p, fmt): return {'H.265': 'H265'}
            def SetCurrentRenderFormatAndCodec(p, *a): return True
            def SetCurrentRenderMode(p, m): return True
            def SetRenderSettings(p, d): return True
            def AddRenderJob(p): (out / 'x.mp4').write_bytes(b'x'); return 'j1'
            def GetRenderJobStatus(p, j): return {'JobStatus': 'Complete'}
            def DeleteRenderJob(p, j): return True
            def SetCurrentTimeline(p, t): return True
        class R:
            def OpenPage(r, k): return True
        fakes = ((resolve, 'project', lambda j, *a, **k: (R(), None, P())), (resolve, 'timeline', lambda p, n: TL()), (resolve, 'fresh_render', lambda p, *a: None),
                 (resolve, 'wait_render', lambda *a, **k: None), (resolve, 'export_target', lambda j, o, sec, n, *a: (out, 'x', 'mp4')),
                 (resolve, 'probe', lambda f: {'width': case.job.W, 'height': case.job.H, 'codec_name': 'hevc'}), (resolve, 'limit_peak', lambda f, *a, **k: None),
                 (A, 'render_size_problems', lambda j: []))
        for mod, k, v in fakes:
            case.addCleanup(setattr, mod, k, getattr(mod, k)); setattr(mod, k, v)


class ExportGateTests(Base):
    def setUp(self):
        super().setUp(); self.job.cfg.update(review_timeline='v1_卡点审核', main_timeline='v1', 免修音='（测试）'); self.job.save()

    def test_export_needs_the_users_words(self):
        for empty in (None, '', '   ', '\n'):
            with self.assertRaisesRegex(SystemExit, '(?s)--user-ok.*AI 不能替用户说'): draft.export_gate(self.job, user_ok=empty)
            with self.assertRaisesRegex(SystemExit, '--user-ok'): resolve.export(self.job, user_ok=empty)
        self.assertEqual(draft.export_gate(self.job, user_ok='  看完了，可以导出  '), {'via': '对话', 'user_said': '看完了，可以导出'})

    def test_command_line_refuses_without_user_ok(self):
        r = subprocess.run([sys.executable, '-B', str(S), 'export', str(self.d)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertNotEqual(r.returncode, 0); self.assertIn('--user-ok', r.stderr + r.stdout)
        r = subprocess.run([sys.executable, '-B', str(S), 'export', str(self.d), '--user-ok', ' '], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertNotEqual(r.returncode, 0); self.assertIn('用户的原话', r.stderr + r.stdout)
        self.assertNotIn('export_ok', rj(self.d / 'job.json'))
        h = subprocess.run([sys.executable, '-B', str(S), '-h'], capture_output=True, text=True).stdout
        for gone in ('workbench', 'home', 'task'): self.assertNotIn(gone, h.split('{')[1].split('}')[0].split(','))

    def test_export_records_the_users_words_verbatim(self):
        out = self.tmp / '导出'; out.mkdir(); FakeExport(out).install(self)
        said = '我在达芬奇里看完了，没问题，导出吧！'
        f, _ = quiet(resolve.export, self.job, user_ok=said, balance=False)
        self.assertEqual(f, out / 'x.mp4')
        ok = rj(self.d / 'job.json')['export_ok']
        self.assertEqual((ok['via'], ok['user_said'], ok['timeline']), ('对话', said, 'v1_卡点审核')); self.assertTrue(ok['at'])
        self.assertNotIn('settled_at', ok)

    def test_trial_export_of_a_few_seconds_is_not_gated(self):
        self.addCleanup(setattr, resolve, 'project', resolve.project)
        class Reached(Exception): pass
        def stop(*a, **k): raise Reached()
        resolve.project = stop
        with self.assertRaises(Reached): quiet(resolve.export, self.job, seconds=5)

    def test_render_marks_are_restored(self):
        # 回归测试：脚本渲一段会把时间线入点、出点设上不清，用户按空格播放停在出点、跳回入点
        class TL:
            def __init__(s, m): s.m = m; s.calls = []
            def ClearMarkInOut(s, k): s.calls.append(('clear', k)); s.m = {}; return True
            def SetMarkInOut(s, i, o, k): s.calls.append(('set', i, o, k)); s.m[k] = {'in': i, 'out': o}; return True
        t = TL({'video': {'in': 1, 'out': 9}}); t.m = {'video': {'in': 5, 'out': 5}}            # 渲完达芬奇留下的
        resolve.restore_marks(t, {'video': {'in': 1, 'out': 9}, 'audio': {}})
        self.assertEqual(t.m, {'video': {'in': 1, 'out': 9}})
        t2 = TL({'video': {'out': 4495}}); resolve.restore_marks(t2, {'video': {}, 'audio': {}}); self.assertEqual(t2.m, {})   # 原来没有：清掉
        self.assertIn('restore_marks(tl, marks)', Path(resolve.__file__).read_text(encoding='utf-8'))

    def test_export_from_main_copy_when_no_review_line(self):
        # 回归测试：这一轮动画换 4K、删句都直接在主线上做，没有审核线；导出只认审核线，用户说了可以也导不出
        self.job.cfg['review_timeline'] = None; self.job.save(); job = Job(self.d)
        with self.assertRaisesRegex(SystemExit, '--user-ok'): resolve.export(job)                     # 没带用户原话照样拦
        job.cfg.pop('免修音', None)
        class Reached(Exception): pass
        got = {}
        def mc(j, p, need_polish=True, now=None): got['need_polish'] = need_polish; raise Reached()
        for mod, k, v in ((resolve, 'project', lambda j: (None, None, object())), (resolve, 'main_copy', mc), (resolve, 'unseen_gate', lambda *a, **k: None), (A, 'render_size_problems', lambda j: [])):
            self.addCleanup(setattr, mod, k, getattr(mod, k)); setattr(mod, k, v)
        with self.assertRaises(Reached): quiet(resolve.export, job, user_ok='可以导出')
        self.assertTrue(got['need_polish'], 'job.json 没记修音：要主线上开着修音轨')

    def test_clip_size_problems_on_main_copy(self):
        class It:
            def __init__(s, f): s.f = f
            def GetMediaPoolItem(s): return s
            def GetClipProperty(s, k): return s.f
        good, small, pre = (self.tmp / n for n in ('good.mp4', 'small.mp4', 'pre.mp4'))
        for f in (good, small, pre): f.write_bytes(b'x')
        wj(self.job.p('合成', '渲染尺寸.json'), {'items': [{'file': str(pre), 'scale': 50, 'shot': 'A_X', 'name': 'x'}]})
        class TL:
            def GetTrackCount(s, k): return 2
            def GetTrackName(s, k, j): return '动画'
            def GetItemListInTrack(s, k, j): return [It('/a.mov')] if j == 1 else [It(str(good)), It(str(small)), It(str(pre))]
        sizes = {str(good): (self.job.W, self.job.H), str(small): (1080, 1440)}
        self.addCleanup(setattr, resolve, 'probe', resolve.probe)
        resolve.probe = lambda f: dict(zip(('width', 'height'), sizes[str(f)]))
        got = resolve.clip_size_problems(self.job, TL())
        self.assertEqual(len(got), 2); self.assertIn('pre.mp4（动画）是 50% 预览', got[0] + got[1]); self.assertIn('small.mp4（动画）只有 1080×1440', got[0] + got[1])

    def test_main_copy_checks_polish_and_never_touches_main(self):
        class TL:
            def __init__(s, n, tracks): s.n, s.tracks, s.settings, s.dup = n, tracks, {}, []
            def GetName(s): return s.n
            def GetTrackCount(s, k): return len(s.tracks) if k == 'audio' else 0
            def GetTrackName(s, k, j): return s.tracks[j - 1][0]
            def GetIsTrackEnabled(s, k, j): return s.tracks[j - 1][1]
            def GetItemListInTrack(s, k, j): return [1] if s.tracks[j - 1][2] else []
            def GetSetting(s, k): return s.settings.get(k, '')
            def SetSetting(s, k, v): s.settings[k] = v; return True
            def DuplicateTimeline(s, n): c = TL(n, s.tracks); s.dup.append(n); P.lines.append(c); return c
        class P:
            lines = []
            def GetTimelineCount(s): return len(P.lines)
            def GetTimelineByIndex(s, i): return P.lines[i - 1]
            def SetCurrentTimeline(s, t): return True
        main = TL('v4', [('音频 1', True, True)]); P.lines[:] = [main]; self.job.cfg['main_timeline'] = 'v4'
        with self.assertRaisesRegex(SystemExit, '没开着「口播（隔离修音）」轨'): quiet(resolve.main_copy, self.job, P())
        main.tracks = [('音频 1', False, True), (resolve.POLISH_TRACK, True, True)]
        (tl, name), out = quiet(resolve.main_copy, self.job, P(), now='1204-2110')
        self.assertEqual(name, '成片_v4_1204-2110'); self.assertEqual(main.dup, [name]); self.assertEqual(main.settings, {}, '主线不改画幅')
        self.assertEqual(tl.settings['timelineResolutionWidth'], str(self.job.W)); self.assertIn('主线不动', out)


class MachineVoiceTests(Base):
    TOK = [{'c': c, 't0': round(i * 0.3, 3), 't1': round(i * 0.3 + 0.28, 3)} for i, c in enumerate('先看效果再说三种距离最后给结论好')]

    def spec(self, shots): return dict(anchors={}, shots=shots, sounds={}, gain={}, sfx=[], pip={'min_seconds': 1})

    def test_no_face_means_no_face_shots_and_no_pip(self):
        gap = self.spec([{'id': 'B01', 'a': 1.0, 'b': 3.0}])
        self.assertEqual([s['kind'] for s in beats.compile_spec(gap, self.TOK, 5.0)['shots']], ['F', 'B', 'F'])          # 真口播：空着的是露脸段
        with self.assertRaisesRegex(SystemExit, '(?s)机器配音占位.*0.00–1.00 秒.*3.00–5.00 秒.*占位图'): beats.compile_spec(gap, self.TOK, 5.0, no_face=True)
        full = self.spec([{'id': 'B01', 'a': 0.0, 'b': 3.0}, {'id': 'R02', 'a': 3.0, 'b': 5.0}])
        self.assertTrue(all(s.get('pip') for s in beats.compile_spec(full, self.TOK, 5.0, pip_min=1)['shots']))          # 真口播：连续画面放小圆圈
        manual = dict(full, pip={'auto': False, 'pos': {'R02': 'TR'}})
        self.assertEqual([bool(s.get('pip')) for s in beats.compile_spec(manual, self.TOK, 5, pip_min=1)['shots']], [False, True])
        out = beats.compile_spec(full, self.TOK, 5.0, pip_min=1, no_face=True)
        self.assertEqual([s['kind'] for s in out['shots']], ['B', 'B']); self.assertFalse(any(s.get('pip') for s in out['shots']))

    def test_job_carries_the_placeholder_and_checks_follow(self):
        self.assertIsNone(draft.machine_voice(self.job)); self.assertEqual(draft.placeholders(self.job), [])
        miss, _ = guard.polish_missing(self.job); self.assertIn('口播还没修音', miss)
        self.job.cfg['placeholder'] = {'kind': '机器配音', 'record': '/x.json'}
        self.assertTrue(draft.machine_voice(self.job))
        miss, note = guard.polish_missing(self.job); self.assertIsNone(miss); self.assertIn('机器配音占位，不用修音', note)
        ps = draft.placeholders(self.job); self.assertEqual([p['kind'] for p in ps], ['机器配音']); self.assertIn('你录了真口播', ps[0]['text'])

    def test_voice_loudness_check_does_not_block_a_machine_voice(self):
        (self.d / '合成').mkdir(exist_ok=True); (self.d / '合成' / 'A肉.mov').write_bytes(b'x'); wj(self.d / '合成' / '音量.json', {'voice_lufs': -17.6, 'voice_db': 4.8})
        bad, _ = guard.voice(self.job, measure_floor=lambda p: -49.0)
        self.assertEqual(len(bad), 2)                                                              # 真口播：响度偏、底噪高都拦
        self.job.cfg['placeholder'] = {'kind': '机器配音'}
        bad, note = guard.voice(self.job, measure_floor=lambda p: -49.0)
        self.assertEqual(bad, []); self.assertIn('机器配音占位，不按真口播的标准拦', note); self.assertIn('-17.6', note)

    def test_init_reads_the_placeholder_from_the_aroll_project(self):
        from thinkcut import aroll
        a = self.tmp / '机器配音占位_口播_AI剪辑'; (a / '审核').mkdir(parents=True); (a / '交付').mkdir(); (a / '交付' / 'v1.srt').write_text('1\n')
        wj(a / '审核' / 'latest_delivery.json', {'status': 'complete', 'project': 'P1', 'timeline': 'v1_主线', 'frames': 600, 'output': str(a / '交付')})
        rt = {'source': '/x.mov', 'resolution': [2160, 3840], 'fps': [30000, 1001]}
        wj(a / '审核' / 'project_runtime.json', rt); self.assertNotIn('placeholder', aroll.detect(a))
        wj(a / '审核' / 'project_runtime.json', dict(rt, placeholder={'kind': '机器配音', 'record': '/r.json'}))
        self.assertEqual(aroll.detect(a)['placeholder']['kind'], '机器配音')

    def test_pip_step_just_copies_when_there_is_no_face(self):
        self.job.cfg['placeholder'] = {'kind': '机器配音'}
        wj(self.d / '分镜.json', {'shots': [{'id': 'B01', 'kind': 'B', 'a': 0, 'b': 2}]})
        (self.d / '合成').mkdir(exist_ok=True); (self.d / '合成' / 'B肉.mp4').write_bytes(b'video-bytes')
        quiet(overlay.pip, self.job)                                                              # 没有 A肉 也行
        self.assertEqual((self.d / '合成' / 'B肉_小圆圈.mp4').read_bytes(), b'video-bytes')


class PlaceholderImageTests(Base):
    def setUp(self):
        super().setUp()
        spec = rj(self.d / '分镜规格.json')
        spec['shots'] += [{'id': 'R03', 'a': 6, 'b': 8, '占位图': '筒灯离墙 30 公分，光刚好洗到墙面', '口播要点': ['离墙三十公分最舒服']},
                          {'id': 'R04', 'a': 8, 'b': 11, '占位图': ['离墙 15 公分：尖亮的扇贝光斑', '离墙 60 公分：墙是暗的']}]
        wj(self.d / '分镜规格.json', spec)
        self.fake = self.tmp / 'fake_gen.py'       # 生图替身：照任务单里的 Save to 路径各写一张小图；FAIL_ON 里的镜头不出图
        self.fake.write_text('# -*- coding: utf-8 -*-\nimport os, re, sys\nfrom PIL import Image\ntask = open(sys.argv[2], encoding="utf-8").read()\n'
                             'if os.environ.get("FAIL_ON") and os.environ["FAIL_ON"] in sys.argv[2]: sys.exit(3)\n'
                             'for p in re.findall(r"Save to: (.+)", task): Image.new("RGB", (64, 96), (9, 9, 9)).save(p.strip())\n', encoding='utf-8')
        os.environ['THINKCUT_IMAGE_GEN'] = f'{sys.executable} -B {self.fake}'; self.addCleanup(os.environ.pop, 'THINKCUT_IMAGE_GEN', None)

    def test_spec_descriptions_become_picture_shots(self):
        out = beats.live_fields({'id': 'R04', '占位图': ['甲', '乙']}, {'a': 0, 'b': 3}, lambda x: x)
        self.assertEqual(out['图片'], {'文件': ['实拍/占位图/R04_1.png', '实拍/占位图/R04_2.png'], '铺法': '裁满'}); self.assertEqual(out['占位图'], ['甲', '乙'])
        self.assertEqual(beats.live_fields({'id': 'R03', '占位图': '甲'}, {'a': 0, 'b': 3}, lambda x: x)['图片']['文件'], ['实拍/占位图/R03.png'])
        with self.assertRaisesRegex(SystemExit, '有了真素材就把 占位图 删掉'): beats.live_fields({'id': 'R03', '占位图': '甲', '实拍': 'a.mp4'}, {'a': 0, 'b': 3}, lambda x: x)
        with self.assertRaisesRegex(SystemExit, '要写画面描述'): beats.live_fields({'id': 'R03', '占位图': ['']}, {'a': 0, 'b': 3}, lambda x: x)

    def test_generate_then_skip_then_force(self):
        made, out = quiet(draft.gen_images, self.job)
        self.assertEqual(sorted(made), ['R03', 'R04']); self.assertIn('2 个镜头、3 张', out)
        files = sorted(p.name for p in (self.d / '实拍' / '占位图').glob('*.png')); self.assertEqual(files, ['R03.png', 'R04_1.png', 'R04_2.png'])
        task = (self.d / '实拍' / '占位图' / '_生成记录' / '任务_R04.md').read_text(encoding='utf-8')
        self.assertIn('Never ask a question', task)                                                              # 描述含糊也不许反问（真生图试出来的：只写“15 公分”它会反问、不出图）
        self.assertIn('NO "AI generated" badge', task); self.assertIn('SAME camera position', task)              # 不加角标；一组对比同机位、一次出齐
        self.assertIn('Image 2: 离墙 60 公分：墙是暗的', task); self.assertIn('Portrait orientation', task)
        t3 = (self.d / '实拍' / '占位图' / '_生成记录' / '任务_R03.md').read_text(encoding='utf-8')
        self.assertNotIn('SAME camera position', t3); self.assertIn('- 离墙三十公分最舒服', t3)                      # 口播要点带进任务单当上下文
        made, out = quiet(draft.gen_images, self.job); self.assertEqual(made, []); self.assertIn('不用生成', out)        # 已有的不重出（不重复用额度）
        made, _ = quiet(draft.gen_images, self.job, ['R03'], True); self.assertEqual(made, ['R03'])
        self.assertEqual(len(list((self.d / '实拍' / '占位图').glob('R03_旧*.png'))), 1)                                  # --force：旧图改名留着

    def test_failure_names_the_shot_and_keeps_what_worked(self):
        os.environ['FAIL_ON'] = '任务_R04'; self.addCleanup(os.environ.pop, 'FAIL_ON', None)
        with self.assertRaisesRegex(SystemExit, '(?s)没生成出来：R04 缺 R04_1.png、R04_2.png.*生图失败也算一次额度'): quiet(draft.gen_images, self.job)
        self.assertTrue((self.d / '实拍' / '占位图' / 'R03.png').is_file())
        os.environ.pop('FAIL_ON'); made, _ = quiet(draft.gen_images, self.job); self.assertEqual(made, ['R04'])           # 重跑只补缺的

    def test_placeholders_are_listed_until_replaced_with_real_material(self):
        ps = draft.placeholders(self.job); self.assertEqual([p['kind'] for p in ps], ['占位图']); self.assertEqual(ps[0]['shots'], ['R03', 'R04'])
        self.assertIn('2 个镜头的画面是 AI 生成的占位图', ps[0]['text']); self.assertIn('你有真素材了跟 AI 说一声就换', ps[0]['text'])
        spec = rj(self.d / '分镜规格.json'); r3 = next(s for s in spec['shots'] if s['id'] == 'R03'); r3.pop('占位图'); r3['实拍'] = '实拍/真的.mp4'
        wj(self.d / '分镜规格.json', spec)
        self.assertEqual(draft.placeholders(self.job)[0]['shots'], ['R04'])                                             # 换成真素材：不再算占位


class StatusTests(Base):
    def test_cover_without_board_card(self):
        folder = self.pd / '03_成片' / '封面'
        folder.mkdir(parents=True, exist_ok=True)
        img(folder / '横版.png')
        self.assertTrue(dict((name, ok) for name, ok, _ in draft.five(self.job))['封面'])

    def test_five_items_and_final_gate_are_reported(self):
        self.job.cfg.pop('review_timeline', None)
        rows = {n: ok for n, ok, _ in draft.five(self.job)}
        self.assertEqual(list(rows), ['口播剪辑', '动画和画面', '审核线', '封面', '上传文案'])
        self.assertFalse(rows['审核线'] or rows['封面'] or rows['上传文案'])
        self.job.cfg.update(review_timeline='v1_卡点审核'); img(self.pd / '03_成片' / 'cover' / 'c.png')
        meta = rj(self.pd / '项目.json'); meta.update(description='简介', tags=['a']); wj(self.pd / '项目.json', meta)
        rows = {n: ok for n, ok, _ in draft.five(self.job)}
        self.assertTrue(rows['审核线'] and rows['封面'] and rows['上传文案'])
        _, out = quiet(draft.report, self.job)
        self.assertIn('【初稿五项】', out); self.assertIn('初稿还差：', out); self.assertIn('最终闸：整片 4K 导出要带用户在对话里说可以导出的原话', out)
        self.job.cfg['export_ok'] = {'via': '对话', 'user_said': '导吧', 'at': '2026-12-06 10:00:00'}; _, out = quiet(draft.report, self.job)
        self.assertIn('最终闸：已按用户原话导出过（导吧', out)


if __name__ == '__main__':
    unittest.main()
