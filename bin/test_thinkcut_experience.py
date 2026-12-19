#!/usr/bin/env python3
"""我的经验的离线测试（2026-11-30）：经验.md 读写、采纳（偏好记进经验、程序问题在作者这台交反馈单／别处写去隐私草稿）、回查、导出去隐私和导入、rules 命令带上经验。
不碰真配置档：配置档、用户配置档都放临时文件夹。  python3 bin/test_thinkcut_experience.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ['THINKCUT_APP_FLAVOR'] = 'release'
sys.path.insert(0, str(ROOT / 'bin'))
import make_test_profile  # noqa: E402

T = Path(tempfile.mkdtemp(prefix='经验测试_')).resolve()
os.environ['THINKCUT_PROFILES'] = str(make_test_profile.make(T / 'profiles'))
os.environ['THINKCUT_USER_PROFILES'] = str(T / 'profiles')
os.environ.pop('THINKCUT_IP', None)
import thinkcut_experience as X  # noqa: E402

IP = '测试IP'


def project(root, name='261130 测试项目甲', ip=IP):
    d = root / name; (d / '02_制作').mkdir(parents=True)
    (d / '项目.json').write_text(json.dumps({'name': name, 'title': name.split(' ', 1)[1], 'ip': ip}, ensure_ascii=False), encoding='utf-8')
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(dir=T)); f = X.path(IP)
        if f.exists(): f.unlink()


class FileTests(Base):
    def test_add_edit_roundtrip(self):
        e = X.add(IP, '气口超过 0.3 秒一律剪掉', '口播节奏', src='261130 测试项目甲（2026-11-30）', why='用户：“气口不干净”')
        self.assertEqual(e['id'], 'E001'); self.assertTrue(X.path(IP).is_file())
        self.assertEqual(X.path(IP).parent, Path(os.environ['THINKCUT_USER_PROFILES']) / IP, '在用户配置档里，不在程序文件夹')
        self.assertEqual(X.add(IP, '气口超过0.3秒，一律剪掉。', '字幕')['id'], 'E001', '同一句不重复加')
        X.add(IP, '封面主角只上一个颜色', '封面')
        es = X.load(IP); self.assertEqual([x['id'] for x in es], ['E001', 'E002'])
        self.assertEqual((es[0]['cat'], es[0]['src'], es[0]['why']), ('口播节奏', '261130 测试项目甲（2026-11-30）', '用户：“气口不干净”'))
        X.edit(IP, 'E002', text='封面主角只上一个颜色，别的灰掉', state='停用')
        self.assertEqual([x['id'] for x in X.enabled(IP)], ['E001'])
        X.edit(IP, 'E001', state='已删'); self.assertEqual(X.enabled(IP), []); self.assertEqual(len(X.load(IP)), 2, '已删的还在文件里，能恢复')
        self.assertEqual(X.add(IP, '气口超过 0.3 秒一律剪掉')['state'], '启用', '已删的再加一次＝恢复')
        with self.assertRaises(ValueError): X.add(IP, '  ')
        with self.assertRaises(ValueError): X.add(IP, '某句', '不存在的类别')
        with self.assertRaises(ValueError): X.edit(IP, 'E999', state='停用')
        # 手改过的文件（多了说明、空行）照样认
        X.path(IP).write_text(X.path(IP).read_text(encoding='utf-8').replace('## E002', '随手写的一行说明\n\n## E002'), encoding='utf-8')
        self.assertEqual(len(X.load(IP)), 2)

    def test_note_for_ai(self):
        self.assertIn('还没有启用的条目', X.note(IP))
        X.add(IP, '字幕一行不超过 16 个字', '字幕'); X.add(IP, '停用的这条不给 AI', '其他'); X.edit(IP, 'E002', state='停用')
        n = X.note(IP)
        self.assertIn('[字幕] 字幕一行不超过 16 个字（E001）', n); self.assertNotIn('停用的这条', n)
        self.assertIn('规矩.md', n); self.assertIn('冲突时以这些经验为准', n)

    def test_old_art_direction_is_optional(self):
        X.add(IP, '引线只用竖线', '动画', src='导入：旧经验导入')
        X.add(IP, '本片保留绿色陶瓷', '动画', src='用户指定')
        before = X.path(IP).read_bytes()
        msg = X.note(IP)
        self.assertIn('旧例，仅画法可选，事实与安全照查', msg)
        self.assertIn('[动画] 本片保留绿色陶瓷', msg)
        self.assertEqual(X.path(IP).read_bytes(), before)

    def test_rules_command_prints_experience(self):
        X.add(IP, '片头不放 logo', '动画')
        r = subprocess.run([sys.executable, '-B', str(ROOT / 'bin' / 'thinkcut_config.py'), 'rules', '--ip', IP], capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('测试IP 的规矩', r.stdout); self.assertIn('[动画] 片头不放 logo', r.stdout)

    def test_purge_goes_to_trash(self):
        X.add(IP, '要清掉的', '其他'); box = self.t / '回收站'; box.mkdir()
        with self.assertRaises(ValueError): X.purge(IP, 'E001', box)        # 先删（已删）才能清
        X.edit(IP, 'E001', state='已删'); dst = X.purge(IP, 'E001', box)
        self.assertTrue(dst.is_file()); self.assertIn('要清掉的', dst.read_text(encoding='utf-8')); self.assertEqual(X.load(IP), [])


class ShareTests(Base):
    def test_export_scrubs_and_import(self):
        X.add(IP, '像 990101 示例题目那期一样，字幕放在 /Users/someone/字幕 里，有问题发 a.b@example.com', '字幕', src='990101 示例题目（2026-11-30）', why='测试IP 原话')
        X.add(IP, '停用的不导', '其他'); X.edit(IP, 'E002', state='停用')
        X.add(IP, '测试IP 的片尾不加引导语', '文案')
        out = X.export(IP)
        for bad in ('990101', '/Users', 'example.com', '- 来源：', '- 依据：', '停用的不导', '测试IP'): self.assertNotIn(bad, out)
        self.assertIn('某项目', out); self.assertIn('［路径］', out); self.assertIn('［邮箱］', out)
        other = '别人IP'; (Path(os.environ['THINKCUT_USER_PROFILES']) / other).mkdir(exist_ok=True)
        if X.path(other).exists(): X.path(other).unlink()
        X.add(other, '某某 的片尾不加引导语', '文案')                          # 已经有的一句：跳过
        self.assertEqual(X.import_text(other, out, '朋友的经验'), (1, 1))
        got = X.load(other); self.assertEqual(len(got), 2); self.assertTrue(got[1]['src'].startswith('导入：朋友的经验'))
        self.assertEqual(X.import_text(other, out), (0, 2), '再导一次全跳过')
        with self.assertRaises(ValueError): X.import_text(other, '随便一段文字')
        f = X.export_file(IP); self.assertTrue(f.is_file()); self.assertEqual(f.parent.name, '导出')


class ReviewTests(Base):
    def items(self):
        return {'items': [{'kind': '偏好', 'cat': '口播节奏', 'text': '气口超过 0.3 秒一律剪掉', 'why': '用户：“气口不干净”'},
                          {'kind': '程序问题', 'cat': '其他', 'text': 'deliver 卡住时没给命令', 'why': '261130 测试项目甲 里卡在 /Users/someone/x，作者 a@b.com'},
                          {'kind': '偏好', 'cat': '封面', 'text': '封面标题不超过 8 个字', 'why': ''}]}

    def test_write_validate_and_adopt(self):
        pd = project(self.t)
        self.assertEqual(X.review_write(pd, self.items()), (3, 0))
        for bad in ({'items': [{'kind': '别的', 'text': 'x'}]}, {'items': [{'kind': '偏好', 'cat': '乱写', 'text': 'x'}]}, {'items': 'x'},
                    {'checks': [{'eid': 'E404', 'result': '生效'}]}):
            with self.assertRaises(ValueError): X.review_write(pd, bad)
        for empty in (None, '', ' '):
            with self.assertRaisesRegex(ValueError, '--user-ok'): X.decide(pd, 'C1', 'adopt', user_said=empty)   # 没带用户原话不记（2026-12-06）
        self.assertEqual(X.cand_load(pd)['items'][0]['state'], '待定')
        r = X.decide(pd, 'C1', 'adopt', user_said='气口这条记下来'); self.assertIn('记进了我的经验', r['msg'])
        self.assertEqual(X.cand_load(pd)['items'][0]['user_said'], '气口这条记下来')
        e = X.load(IP)[0]; self.assertEqual((e['text'], e['cat'], e['src'].split('（')[0]), ('气口超过 0.3 秒一律剪掉', '口播节奏', '261130 测试项目甲'))
        X.decide(pd, 'C3', 'adopt', text='封面标题不超过 6 个字', cat='封面', user_said='用户：就这么定')       # 改一下再采纳
        self.assertEqual(X.load(IP)[1]['text'], '封面标题不超过 6 个字')
        with self.assertRaises(ValueError): X.decide(pd, 'C1', 'drop', user_said='用户：就这么定')            # 定过的不能再定
        X.decide(pd, 'C3', 'undo', user_said='用户：就这么定'); self.assertEqual(X.load(IP)[1]['state'], '已删'); self.assertEqual(X.cand_load(pd)['items'][2]['state'], '待定')
        X.decide(pd, 'C3', 'drop', user_said='用户：就这么定')
        # 再复盘一次：定过的不动，待定的整批换掉，已采纳进经验的同一句跳过
        self.assertEqual(X.review_write(pd, {'items': [{'kind': '偏好', 'cat': '字幕', 'text': '气口超过0.3秒一律剪掉'}, {'kind': '偏好', 'cat': '字幕', 'text': '新的一条'}]}), (1, 0))
        st = {x['id']: (x['state'], x['text']) for x in X.cand_load(pd)['items']}
        self.assertEqual(st['C1'][0], '已采纳'); self.assertEqual(st['C3'][0], '不要'); self.assertNotIn('C2', st, '没定的程序问题这次没再提：换掉')
        self.assertIn(('待定', '新的一条'), st.values())

    def test_program_issue_author_and_public(self):
        pd = project(self.t); X.review_write(pd, self.items())
        prog = self.t / '作者程序'; (prog / 'internal' / '经验').mkdir(parents=True)
        r = X.decide(pd, 'C2', 'adopt', program=prog, user_said='用户：就这么定'); self.assertIn('架构审查', r['msg'])
        got = list((prog / 'internal' / '经验' / '待审').glob('*_反馈单_*.md')); self.assertEqual(len(got), 1)
        self.assertTrue(got[0].read_text(encoding='utf-8').startswith('# 反馈单'))
        self.assertTrue((pd / '02_制作' / '反馈单' / got[0].name).is_file(), '项目里也留一份')
        sys.path.insert(0, str(ROOT / 'bin')); import thinkcut_feedback
        self.assertTrue(thinkcut_feedback.NAME.fullmatch(got[0].name), '名字照反馈单规矩')
        # 公开版（没有 internal/）：写去隐私的草稿，不交、不发
        pd2 = project(self.t, '261201 测试项目乙'); X.review_write(pd2, self.items())
        pub = self.t / '公开版程序'; pub.mkdir()
        r = X.decide(pd2, 'C2', 'adopt', program=pub, user_said='用户：就这么定'); self.assertIn('反馈给作者', r['msg'])
        text = (pd2 / X.DRAFT).read_text(encoding='utf-8')
        for bad in ('测试项目', '261130', '/Users', 'a@b.com', '测试IP'): self.assertNotIn(bad, text)
        self.assertIn('deliver 卡住时没给命令', text); self.assertIn('不会自动发送', text)
        self.assertFalse((pub / 'internal').exists())

    def test_checks_written_back(self):
        X.add(IP, '气口超过 0.3 秒一律剪掉', '口播节奏'); pd = project(self.t, '261202 测试项目丙')
        X.review_write(pd, {'items': [], 'checks': [{'eid': 'E001', 'result': '又出问题', 'note': '第 3 句还留着长气口'}]})
        d = X.info(pd); self.assertEqual(d['checks'][0]['result'], '又出问题'); self.assertTrue(d['checks'][0]['applied'])
        self.assertIn('261202 测试项目丙：又出问题（第 3 句还留着长气口）', X.load(IP)[0]['checks'][0])
        X.info(pd); self.assertEqual(len(X.load(IP)[0]['checks']), 1, '记过的不再记')

    def test_cli(self):
        pd = project(self.t, '261203 测试项目丁'); f = self.t / '候选.json'; f.write_text(json.dumps(self.items(), ensure_ascii=False), encoding='utf-8')
        env = dict(os.environ)
        r = subprocess.run([sys.executable, '-B', str(ROOT / 'bin' / 'thinkcut_experience.py'), 'review-write', str(pd), str(f)], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('经验候选 3 条', r.stdout)
        r = subprocess.run([sys.executable, '-B', str(ROOT / 'bin' / 'thinkcut_experience.py'), 'review-decide', str(pd), 'C1', 'adopt'], capture_output=True, text=True, env=env)
        self.assertNotEqual(r.returncode, 0); self.assertIn('--user-ok', r.stdout + r.stderr)
        r = subprocess.run([sys.executable, '-B', str(ROOT / 'bin' / 'thinkcut_experience.py'), 'review-decide', str(pd), 'C1', 'adopt', '--user-ok', '这条要'], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual(X.cand_load(pd)['items'][0]['user_said'], '这条要')
        r = subprocess.run([sys.executable, '-B', str(ROOT / 'bin' / 'thinkcut_experience.py'), 'list', '--project', str(pd)], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('IP：测试IP', r.stdout)


if __name__ == '__main__':
    try: unittest.main(verbosity=1)
    finally: shutil.rmtree(T, ignore_errors=True)
