# -*- coding: utf-8 -*-
"""达芬奇工程里只留两条时间线：主线＋审核线（2026-11-28 用户：“这时间线每次建的太多了，我觉得我们最多就2个时间线就行了”；查清花字记录靠主线里的片段编号，删了再导回来认不出，用户定留 2 条）。

程序建的时间线：交付口播建主线（无字幕基线是中间步骤）、review 建审核线、aroll-polish 复制的“<主线>_修音”、配 B-roll 的历史副本和短审核线、
达芬奇 MCP 每次处理自动存的“_archived_vNN”备份。每一步做完只留当前这一条：其余程序建的先导出 DRT 到项目的 02_制作/旧时间线/，
读回文件在才从达芬奇删掉（要找回：达芬奇里 文件 → 导入 → 时间线，选那个 .drt）。用户自己建的、改过名的不认、不动。
交付后只留新主线；建好审核线后留主线和这条审核线（主线不删：花字、B-roll 的操作记录靠它里面的片段编号）。主线万一不在了（老做法、手误），restore() 按收起来时导出的 DRT 导回来。

交付（core/engine/src/import_mvp_delivery.py，跑在达芬奇 MCP 的 Python 里）和 thinkcut-edit（系统 Python 3.9）都用这一份，只用标准库，直接用达芬奇脚本接口对象。
"""
import json
import os
import re
import time
from pathlib import Path

RECORD = '时间线记录.json'
FOLDER = '旧时间线'
FORMAT_KEYS = ('timelineResolutionWidth', 'timelineResolutionHeight', 'timelineInputResMismatchBehavior')
# 交付建的主线、无字幕基线、半成品（名字前面是剪口播工程名）
# 主线名 2026-12-01 起去掉哈希（v4_主线_1201-2111，同一分钟又存一版加秒 v4_主线_1201-211130）；老名字带 _<4 位哈希>，照样认
MAIN = re.compile(r'_(主线_\d{4}-\d{4}(?:\d{2})?(?:_[0-9a-f]{4})?|紧剪_[0-9a-f]{12}_含字幕)$')
DELIVERY = re.compile(r'_(紧剪_[0-9a-f]{12}_(含字幕|无字幕)|无字幕_[0-9a-f]{12}|主线_\d{4}-\d{4}(?:\d{2})?(?:_[0-9a-f]{4})?(_未完成_[0-9a-f]{6})?)$')
# 别的步骤建的：修音副本、默认名的审核线、审核线重建时的临时名；配 B-roll 的历史副本和短审核线；花字音效的审片线（审片_<原线>_<时间>、它的 _无音效源）
# 2026-12-01 起默认名短了：修音 v4_修音_1201-2111、默认审核线 v4_审核_1201-2111（主线的版本和时间，见 short()）；老的 <主线>_修音、<主线>_卡点审核 照样认
DERIVED = re.compile(r'_(修音|卡点审核)$|_(修音|审核)_\d{4}-\d{4}(\d{2})?$|_建线中$|^B-roll(历史|审核)_|^审片_.+_\d{4}')
# 达芬奇 MCP 自动存的备份（和 bin/davinci_mcp_policy.py 的 BACKUP 一样）
BACKUP = re.compile(r'^(.*)(?:_archived_v\d+|_rolled_back_\d{6})$')


SHORT = re.compile(r'^(.+?)_主线_(\d{4}-\d{4}(?:\d{2})?)(?:_[0-9a-f]{4})?$')


def short(main, what):
    """从主线派生的线起短名（2026-12-01 用户：“时间线起名字尽量写清楚是改了什么或者是做什么的前提下，尽量名字短一些”）：
    v4_主线_1201-2111(_哈希) + 修音 → v4_修音_1201-2111。主线名不是程序的样子返回 None（调用方用老名字）。"""
    m = SHORT.match(main or '')
    return f'{m[1]}_{what}_{m[2]}' if m else None


def folder(start):
    """旧时间线文件夹：往上找到项目（有 项目.json）就是 <项目>/02_制作/旧时间线；不在项目里（老片子、测试）就是 start/旧时间线。"""
    start = Path(start).resolve()
    root = next((q for q in (start, *start.parents) if (q / '项目.json').is_file()), None)
    return (root / '02_制作' / FOLDER) if root else (start / FOLDER)


def load(d):
    f = Path(d) / RECORD
    try: data = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError): data = {}
    data.setdefault('说明', '程序建过的时间线和收起来的 DRT（bin/davinci_timelines.py 写）。要找回某条：达芬奇里 文件 → 导入 → 时间线，选对应 .drt')
    data.setdefault('mine', []); data.setdefault('retired', []); data.setdefault('base', {})
    return data


def save(d, data):
    d = Path(d); d.mkdir(parents=True, exist_ok=True)
    tmp = d / ('.' + RECORD + '.partial')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8'); os.replace(tmp, d / RECORD)


def remember(d, *names):
    """记下程序建的时间线名字（审核线可以叫任何名字，靠这份记录认）。"""
    data = load(d)
    for n in names:
        if n and n not in data['mine']: data['mine'].append(n)
    save(d, data)


def is_mine(name, known=(), names=()):
    """这条是不是程序建的。known：记录里和调用方另外知道的名字；names：工程里现有的名字（MCP 备份的原线已经没了也算程序的）。"""
    if name in known or DELIVERY.search(name) or DERIVED.search(name): return True
    m = BACKUP.match(name)
    return bool(m) and (is_mine(m[1], known) or m[1] not in names)


def _all(project):
    return [project.GetTimelineByIndex(i + 1) for i in range(project.GetTimelineCount())]


def _stamp():
    return time.strftime('%y%m%d-%H%M%S')


def retire(resolve, project, keep, d, known=(), only=None, say=print):
    """把程序建的、不在 keep 里的时间线收起来：逐条导出 DRT 到 d，文件在了才删。only：只收这些名字（还得是程序建的）。
    返回收掉的名字；导不出 DRT 的不删，说一句留着。用户建的、改过名的不动。删之前先切到 keep 里的第一条（当前时间线删不了）。"""
    keep = [k for k in ([keep] if isinstance(keep, str) else keep) if k]
    data = load(d); known = set(known) | set(data['mine'])
    lines = _all(project); names = {t.GetName() for t in lines}
    pick = [t for t in lines if t.GetName() not in keep and is_mine(t.GetName(), known, names) and (only is None or t.GetName() in only)]
    if not pick: return []
    d = Path(d); d.mkdir(parents=True, exist_ok=True)
    stay = next((t for t in lines if t.GetName() in keep), None)
    if stay: project.SetCurrentTimeline(stay)
    gone, done, stamp = [], [], _stamp()
    for t in pick:
        name = t.GetName(); path = d / f'{stamp}_{re.sub(r"[/:]", "_", name)}.drt'
        try: ok = t.Export(str(path), resolve.EXPORT_DRT)
        except Exception: ok = False
        if not ok or not path.is_file() or not path.stat().st_size:
            say(f'【注意】时间线「{name}」导不出备份文件，这次没删它，留在达芬奇里'); continue
        row = {'name': name, 'drt': str(path), 'at': time.strftime('%F %T')}
        if MAIN.search(name):        # 主线：记成底稿（重建审核线时导回来），画幅留着给下一版主线沿用
            row['settings'] = {k: t.GetSetting(k) for k in FORMAT_KEYS}
            data['base'][name] = str(path)
        data['retired'].append(row); gone.append(t); done.append(name)
    if gone and not project.GetMediaPool().DeleteTimelines(gone):
        save(d, data); raise RuntimeError('删时间线失败（备份文件已导出在 ' + str(d) + '）：' + '、'.join(t.GetName() for t in gone))
    save(d, data)
    left = {t.GetName() for t in _all(project)}
    still = [n for n in done if n in left]
    if still: raise RuntimeError('删完读回这些时间线还在：' + '、'.join(still))
    return done


def base_of(d, name):
    """主线收起来时导出的 DRT（底稿）；没有返回 None。"""
    p = load(d)['base'].get(name)
    return Path(p) if p and Path(p).is_file() else None


def last_main_format(d):
    """最近收起来的那条主线的画幅设置（下一版主线沿用）；没有返回 None。"""
    rows = [r for r in load(d)['retired'] if r.get('settings')]
    return rows[-1] if rows else None


def restore(project, name, d):
    """把收起来的主线按底稿 DRT 导回来，名字照旧。已经在就直接返回它；没有底稿返回 None。"""
    have = next((t for t in _all(project) if t.GetName() == name), None)
    if have: return have
    path = base_of(d, name)
    if not path: return None
    t = project.GetMediaPool().ImportTimelineFromFile(str(path), {'timelineName': name, 'importSourceClips': False})
    if not t: raise RuntimeError(f'主线「{name}」从底稿 {path} 导不回来')
    if t.GetName() != name: t.SetName(name)
    return t
