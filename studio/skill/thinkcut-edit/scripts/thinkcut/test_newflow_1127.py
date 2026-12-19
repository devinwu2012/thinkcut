# -*- coding: utf-8 -*-
"""261114 新流程口播反馈单（2026-11-27）离线回归：
新1 剪口播交付后一条命令修音（aroll-polish：主线副本上做，不要动画项目、主线不动）；
新2 修音后分段响度补齐、底噪提示。"""
import subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np                                                       # noqa: E402
from thinkcut import resolve, voice                                      # noqa: E402
from thinkcut.common import Job, wj, rj                                  # noqa: E402
from thinkcut.test_tools_1121 import FakeResolve, FTL, quiet, speech, FPS   # noqa: E402


def uneven_speech(path, seconds=60, quiet_from=20, quiet_to=30, drop_db=6):
    """像口播的测试音，其中一段整体小 drop_db（原片收音时离麦远了，261114 的 48–60 秒那种）。"""
    sr = 48000; rng = np.random.default_rng(3); t = np.arange(int(seconds * sr)) / sr
    f0 = 160 + 30 * np.sin(2 * np.pi * 0.7 * t)
    v = sum(np.sin(2 * np.pi * np.cumsum(f0 * k) / sr) / k for k in range(1, 18))
    syl = ((t % 0.32) < 0.24) & ((t % 4.0) < 3.0)
    v = 0.08 * v * np.convolve(syl.astype(float), np.ones(480) / 480, 'same')
    v[(t >= quiet_from) & (t < quiet_to)] *= 10 ** (-drop_db / 20)
    v = v + rng.normal(0, 10 ** (-80 / 20), len(t))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', '2', '-i', '-', '-c:a', 'pcm_s24le', str(path)],
                   input=np.stack([v, v], 1).astype(np.float32).tobytes(), check=True)
    return path


class SegmentLoudnessTests(unittest.TestCase):
    def test_quiet_stretch_is_evened_out_on_the_polished_track(self):
        with tempfile.TemporaryDirectory() as t:
            src = uneven_speech(Path(t) / '隔离.wav')
            before = voice.uneven(voice.segments(voice.momentary(src)))
            self.assertEqual([(a, b) for a, b, _ in before], [(20.0, 30.0)])
            notes = []; _, lufs, pk, _ = voice.polish(src, Path(t) / '修音.wav', notes=notes)
            after = voice.uneven(voice.segments(voice.momentary(Path(t) / '修音.wav')))
            self.assertEqual(after, [])                                  # 补完和中位数差都 ≤ 1.5 LU
            self.assertTrue(any(n.startswith('分段补齐：20–30 秒') for n in notes), notes)
            self.assertLess(abs(lufs - voice.TARGET_LUFS), 1.0); self.assertLessEqual(pk, -1.0)
            self.assertFalse(list(Path(t).glob('*_补段.wav')) + list(Path(t).glob('*_未定响度.wav')))

    def test_even_speech_is_not_touched(self):
        rows = [(k * 10.0, k * 10.0 + 10, -20.0 + (0.5 if k % 2 else 0)) for k in range(6)] + [(60.0, 64.0, None)]
        self.assertEqual(voice.gain_curve(rows), [])

    def test_floor_hint_does_not_suggest_amount_when_gain_lifted_the_noise(self):
        self.assertNotIn('--amount', voice.floor_hint(16.9, 80))       # 261114：整体 +16.9 dB，70、80 都是 -54
        self.assertIn('--amount 80', voice.floor_hint(4.0, 70))


class NamedTL(FTL):
    def __init__(s, name, n, tracks): super().__init__(n, tracks); s.name = name
    def GetName(s): return s.name


class CurrentTL(NamedTL):
    """音轨开关像真达芬奇一样只认当前时间线（达芬奇经验.md 2026-11-27）：对不是当前的时间线读写，读写的是当前那条的第 n 条轨。"""
    def __init__(s, R, name, n, tracks): super().__init__(name, n, tracks); s.R = R
    def GetIsTrackEnabled(s, k, j): return s.R.current.tracks[k][j - 1]['enabled']
    def SetTrackEnable(s, k, j, v): s.R.current.tracks[k][j - 1]['enabled'] = v; return True


class ArollResolve(FakeResolve):
    """假达芬奇：工程里只有剪口播交付的主线；能复制时间线；SetCurrentTimeline 真切换（放片段、音轨开关都只作用在当前时间线）。"""
    def __init__(s, n, d, main):
        super().__init__(n, d)
        s.lines = [CurrentTL(s, main, n, s.tl.tracks['audio'])]; s.tl = s.lines[0]
    @property
    def current(s): return s.tl
    def SetCurrentTimeline(s, tl): s.tl = tl; return True
    def GetCurrentTimeline(s): return s.tl
    def GetTimelineCount(s): return len(s.lines)
    def GetTimelineByIndex(s, i): return s.lines[i - 1]


def delivered(tmp, main='v4_主线_1127-1211_e67a', frames=None):
    """剪口播工程（已交付到达芬奇）：项目/02_制作/<片名>_AI剪辑。"""
    frames = frames or round(40 * FPS)
    root = Path(tmp) / '项目'; (root / '01_原始素材').mkdir(parents=True); wj(root / '项目.json', {'name': '261114 测试片'})
    a = root / '02_制作' / '口播_AI剪辑'; out = a / '交付'; out.mkdir(parents=True); (out / f'{main}.srt').write_text('1\n')
    wj(a / '审核' / 'latest_delivery.json', {'status': 'complete', 'output': str(out), 'project': '261114 测试片', 'timeline': main, 'frames': frames})
    wj(a / '审核' / 'project_runtime.json', {'source': '/x/原片.mov', 'fps': [30000, 1001], 'resolution': [2160, 3840], 'speed': 1.2})
    for name in ('review_v2_state.json',): wj(a / '审核' / name, {})
    return root, a


class ArollPolishTests(unittest.TestCase):
    def test_one_command_polishes_a_copy_of_the_main_line(self):
        with tempfile.TemporaryDirectory() as t:
            root, a = delivered(t)
            R = ArollResolve(round(40 * FPS), a, 'v4_主线_1127-1211_e67a')
            def duplicate(name):
                copy = CurrentTL(R, name, R.n, [dict(x, items=list(x['items'])) for x in R.lines[0].tracks['audio']]); R.lines.append(copy); return copy
            R.lines[0].DuplicateTimeline = duplicate
            old = resolve.project; resolve.project = lambda job: (R, R, R); self.addCleanup(setattr, resolve, 'project', old)
            out, said = quiet(voice.aroll_cmd, a)
            self.assertEqual([x.name for x in R.lines], ['v4_主线_1127-1211_e67a', 'v4_修音_1127-1211'])      # 2026-12-01 起修音副本短名
            main, copy = R.lines
            for tl in (main, copy):                                         # 2026-12-01 起主线也放修音：两条都是 修音轨 1 段、音频 1 关
                A = tl.tracks['audio']
                self.assertFalse(A[0]['enabled'], tl.name); self.assertEqual(A[-1]['name'], resolve.POLISH_TRACK)
                self.assertTrue(A[-1]['enabled']); self.assertEqual(len(A[-1]['items']), 1); self.assertEqual(A[-1]['items'][0].n, out.name)
                self.assertEqual(A[-1]['items'][0].s, tl.st)                # 和副本一样从时间线开头对齐放
            self.assertEqual(len(main.tracks['audio']), 4)                  # 主线只多一条修音轨，原轨不删
            self.assertEqual(R.current, main)                               # 做完达芬奇停在主线上
            j = rj(a / '修音' / 'job.json')
            self.assertEqual((j['main_timeline'], j['review_timeline'], j['aroll']), ('v4_主线_1127-1211_e67a', 'v4_修音_1127-1211', str(a.resolve())))
            self.assertEqual(j['voice_polish']['file'], str(out)); self.assertIn('gain_db', j['voice_polish'])
            self.assertFalse((root / '02_制作' / '自动剪辑').exists())     # 不要动画项目
            out2, _ = quiet(voice.aroll_cmd, a)                             # 再跑：用已有的副本，不再复制；主线上清空重放，不多加轨
            self.assertEqual(len(R.lines), 2); self.assertEqual(len(main.tracks['audio']), 4)
            self.assertEqual([i.n for i in main.tracks['audio'][-1]['items']], [out2.name])


# ---------------- 2026-12-01 修音进主线：重剪后自动重修 ----------------
CORE_BIN = Path(__file__).resolve().parents[5] / 'core' / 'bin'


def edit_project():
    if str(CORE_BIN) not in sys.path: sys.path.insert(0, str(CORE_BIN))
    import edit_project as ep
    return ep


class RepolishAfterDeliver1201Tests(unittest.TestCase):
    """用户 2026-12-01：「我用 LG 这个电视播放这个声音还是很小……」——11-30 重剪出新主线，修音记录还是 11-27 那条主线的，没人重修。"""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root, self.a = delivered(self.tmp.name, main='v4_主线_1130-2201_b1c2')
        self.ep = edit_project(); self.calls = []
        old = self.ep.subprocess.run
        def fake(cmd, **k): self.calls.append((cmd, k.get('env') or {})); return subprocess.CompletedProcess(cmd, self.code)
        self.ep.subprocess.run = fake; self.addCleanup(setattr, self.ep.subprocess, 'run', old)
        self.code = 0

    def record(self, main, frames=None):
        wj(self.a / '修音' / 'job.json', {'main_timeline': main, 'frames': frames or round(40 * FPS), 'voice_polish': {'file': '/x/口播_隔离修音.wav'}})

    def test_stale_record_repolishes_the_new_main_inside_the_lock(self):
        self.record('v4_主线_1127-1211_e67a')                            # 11-27 那条主线修过音
        ok, said = quiet(self.ep.auto_polish, self.a, self.a / '审核')
        self.assertTrue(ok); self.assertEqual(len(self.calls), 1)
        cmd, env = self.calls[0]
        self.assertEqual(cmd[-2:], ['aroll-polish', str(self.a)])
        self.assertEqual(env.get('THINKCUT_RESOLVE_LOCK_PARENT'), str(__import__('os').getpid()))     # 子进程认得锁是父进程拿着的
        self.assertIn('v4_主线_1127-1211_e67a', said)

    def test_same_length_but_different_frames_also_repolishes(self):
        self.record('v4_主线_1130-2201_b1c2', frames=999)
        quiet(self.ep.auto_polish, self.a, self.a / '审核'); self.assertEqual(len(self.calls), 1)

    def test_current_or_missing_record_does_nothing(self):
        self.assertTrue(quiet(self.ep.auto_polish, self.a, self.a / '审核')[0])            # 从没修过音：不自动修
        self.record('v4_主线_1130-2201_b1c2')
        self.assertTrue(quiet(self.ep.auto_polish, self.a, self.a / '审核')[0])            # 已经是新主线的
        self.assertEqual(self.calls, [])

    def test_failed_polish_keeps_the_delivery_and_says_main_is_raw(self):
        self.record('v4_主线_1127-1211_e67a'); self.code = 1
        ok, said = quiet(self.ep.auto_polish, self.a, self.a / '审核')
        self.assertFalse(ok); self.assertIn('主线还是相机原声（没修音）', said); self.assertIn('重新修音', said)

    def test_child_shares_the_parents_davinci_lock(self):
        """真文件锁：deliver 拿着达芬奇写入锁时，带 THINKCUT_RESOLVE_LOCK_PARENT 的子进程直接接着写；不带的照旧被拦。"""
        import os
        lock = Path(self.tmp.name) / 'resolve-write.lock'
        env = {k: v for k, v in os.environ.items() if k not in ('THINKCUT_DV_WAIT', 'THINKCUT_DV_WAIT_FILE', 'THINKCUT_RESOLVE_LOCK_PARENT')}
        env['THINKCUT_RESOLVE_LOCK'] = str(lock); old = os.environ.get('THINKCUT_RESOLVE_LOCK'); os.environ['THINKCUT_RESOLVE_LOCK'] = str(lock)
        self.addCleanup(lambda: os.environ.pop('THINKCUT_RESOLVE_LOCK') if old is None else os.environ.__setitem__('THINKCUT_RESOLVE_LOCK', old))
        code = 'from thinkcut import resolve; print(resolve.lock(None, "aroll-polish").get("接着写", "自己拿的")); resolve.unlock()'
        real = old_run                                                  # setUp 换掉了 subprocess.run，这里要真起子进程
        with self.ep.resolve_write_lock(self.a / '审核'):
            child = lambda e: real([sys.executable, '-B', '-c', code], cwd=str(Path(__file__).resolve().parents[1]), env=e, capture_output=True, text=True, timeout=60)
            r = child(dict(env, THINKCUT_RESOLVE_LOCK_PARENT=str(os.getpid())))
            self.assertEqual((r.returncode, r.stdout.strip()), (0, '父进程拿着锁'), r.stderr)
            r = child(env)
            self.assertNotEqual(r.returncode, 0); self.assertIn('达芬奇正被另一个命令占用', r.stdout + r.stderr)
            r = child(dict(env, THINKCUT_RESOLVE_LOCK_PARENT='1'))                    # 冒充别的父进程：不认
            self.assertNotEqual(r.returncode, 0)


old_run = subprocess.run


if __name__ == '__main__':
    unittest.main()
