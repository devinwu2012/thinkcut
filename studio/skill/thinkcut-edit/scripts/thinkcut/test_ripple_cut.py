"""主线上直接删一句、后面整体往前挪之后：words --cut 让字时间和审片意见跟着挪（2026-12-03 一期片子主线删了一句后，字比画面晚 3.4 秒）。"""
import json, tempfile, unittest
from pathlib import Path
from . import aroll, workbench
from .common import Job


def _job(tmp):
    d = Path(tmp) / '02_制作' / '自动剪辑'; (d / '审片工作台').mkdir(parents=True)
    (d / 'job.json').write_text(json.dumps({'project': '测试片', 'fps': '30/1'}), encoding='utf-8')
    toks = [{'u': 0 if i < 4 else 1 if i < 8 else 2, 'c': c, 't0': i * 1.0, 't1': i * 1.0 + 1.0} for i, c in enumerate('网络很好客户要求但以我们')]
    (d / '口播字时间.json').write_text(json.dumps({'tokens': toks}), encoding='utf-8')
    (d / '审片工作台' / '标记.json').write_text(json.dumps({'markers': [
        {'id': 1, 't': 2.0, 'text': '前面'}, {'id': 2, 't': 4.5, 't_end': 7.5, 'text': '删这句'},
        {'id': 3, 't': 9.0, 't_end': 10.0, 'touched': [{'a': 9.0, 'b': 9.5}], 'text': '后面'}]}), encoding='utf-8')
    return Job(str(d))


class RippleCut(unittest.TestCase):
    def test_cut_shifts_words_and_marks(self):
        with tempfile.TemporaryDirectory() as t:
            job = _job(t)
            aroll.cut(job, '120f-240f')                                   # 4–8 秒：“客户要求”
            tok = json.loads((job.dir / '口播字时间.json').read_text())['tokens']
            self.assertEqual(''.join(x['c'] for x in tok), '网络很好但以我们')
            self.assertEqual([x['t0'] for x in tok[4:6]], [4.0, 5.0])      # “但”从 8 秒挪到 4 秒
            ms = {m['id']: m for m in workbench.load(job)['markers']}
            self.assertEqual(ms[1]['t'], 2.0); self.assertEqual((ms[2]['t'], ms[2]['t_end']), (4.0, 4.0))
            self.assertEqual((ms[3]['t'], ms[3]['t_end'], ms[3]['touched'][0]['b']), (5.0, 6.0, 5.5))
            self.assertEqual(Job(str(job.dir))['ripple_cuts'][0]['a'], 4.0)
            with self.assertRaises(SystemExit): aroll.cut(Job(str(job.dir)), '4-8')   # 同一刀不删两次
            with self.assertRaises(SystemExit): aroll.cut(Job(str(job.dir)), '4.01-7.99')   # 帧号换算差一点也算同一刀

    def test_cut_beyond_last_word_refused(self):
        with tempfile.TemporaryDirectory() as t:
            job = _job(t)
            with self.assertRaises(SystemExit) as e: aroll.cut(job, '108000f-108030f')     # 01:00:00:00 那种带偏移的帧号
            self.assertIn('最后一个字', str(e.exception))
            self.assertFalse(Job(str(job.dir)).get('ripple_cuts'))

    def test_script_text_follows_cut(self):
        with tempfile.TemporaryDirectory() as t:
            job = _job(t); aroll.cut(job, '4-8')
            src, sents = workbench.script(Job(str(job.dir)))
            self.assertEqual([s['text'] for s in sents], ['网络很好。', '但以我们。'])
            self.assertEqual(sents[1]['t'], 4.0)


if __name__ == '__main__': unittest.main()
