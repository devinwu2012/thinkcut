# -*- coding: utf-8 -*-
"""达芬奇工程里只留两条时间线：主线＋审核线（2026-11-28 用户：“这时间线每次建的太多了，我觉得我们最多就2个时间线就行了”；查清花字记录靠主线里的片段编号，删了再导回来认不出，用户定留 2 条）。

程序建的时间线：交付口播建主线（无字幕基线是中间步骤）、review 建审核线、aroll-polish 复制的“<主线>_修音”、配 B-roll 的历史副本和短审核线、
达芬奇 MCP 每次处理自动存的“_archived_vNN”备份。每一步做完只留当前这一条：其余程序建的先导出 DRT 到项目的 02_制作/旧时间线/，
读回文件在才从达芬奇删掉（要找回：达芬奇里 文件 → 导入 → 时间线，选那个 .drt）。用户自己建的、改过名的不认、不动。
交付后只留新主线；建好审核线后留主线和这条审核线（主线不删：花字、B-roll 的操作记录靠它里面的片段编号）。主线万一不在了（老做法、手误），restore() 按收起来时导出的 DRT 导回来。
后台 AI（对话侧栏一句、“提交 AI”一轮）每做完一次，审片台服务调 tidy() 再收一次（2026-11-30 261114：对话里的 AI 用达芬奇 MCP 放导航条，留下两条备份没人收，用户停在备份上看）。
不认识的线（主线、当前审核线之外，既不是程序建的、也不是这一轮 AI 新建的）不自动删，记进记录的 ask，审片台顶上问用户“收走／留着”
（2026-12-01 用户：“如果他发现有不是他的时间线应该问我是否删除，我一般都会说是”）：收走＝drop() 照 retire 导 DRT 再删；留着＝keep_user() 记进 user_keep，以后不再问。

交付（core/engine/src/import_mvp_delivery.py，跑在达芬奇 MCP 的 Python 里）和审片台程序（系统 Python 3.9）都用这一份，只用标准库，直接用达芬奇脚本接口对象。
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
# MCP 存备份时把备份放进媒体池的这个文件夹，并把媒体池的当前文件夹留在这里不切回（用户在媒体池里看到的就只有备份）
ARCHIVE_BIN = 'Archive'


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
    data.setdefault('mine', []); data.setdefault('retired', []); data.setdefault('base', {}); data.setdefault('ask', []); data.setdefault('user_keep', [])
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


def tidy(resolve, project, keep, d, known=(), before=None, by_ai=False, say=print):
    """后台 AI 做完一轮后收一次：程序建的（MCP 备份、派生线、记录里的）照 retire() 导出 DRT 再删，留 keep（当前审核线在前、主线在后）。
    before：这一轮开始前工程里的时间线名字；by_ai：这一轮用过达芬奇 MCP。两样都有时，这一轮新出现的线算 AI 建的（包括 AI 把旧主线改名留底）：
    记进记录的 mine，这一轮就收（2026-12-01 用户定，以前是下次再收）。keep 里这一轮前有的线现在不在了（AI 把主线改了名、没另建同名的），
    新线可能就是主线本身：这次不收它，归进不认识的去问。
    不认识的线（keep 之外，不是程序建的、不是这一轮 AI 新建的、用户没说过留着的）不删，记进记录的 ask（审片台问用户）；before 拿不到（达芬奇在播放）时新线也归这里。
    收完当前时间线是备份或已被删，切到 keep 里第一条还在的；原来停在别的线（用户自己的）上就切回那条。
    媒体池的当前文件夹停在 MCP 的 Archive 文件夹上就切回根文件夹。
    返回 {'gone': 收掉的名字, 'backups': 其中几条是 MCP 备份, 'new': 这一轮 AI 新建、已一并收掉的线, 'ask': 要问用户的线, 'switched': (原来停的, 切到的) 或 None, 'folder': 切没切媒体池文件夹}。"""
    keep = [k for k in keep if k]
    names = [t.GetName() for t in _all(project)]
    try: cur = project.GetCurrentTimeline(); was = cur.GetName() if cur else None
    except Exception: was = None
    known = set(known) | set(load(d)['mine'])
    new = []
    if by_ai and before is not None and not any(k in before and k not in names for k in keep):
        new = [n for n in names if n not in before and n not in keep and not BACKUP.match(n) and not is_mine(n, known, set(names))]
        if new: remember(d, *new); known |= set(new)
    gone = retire(resolve, project, keep, d, known, say=say)
    new = [n for n in new if n in gone]
    left = {t.GetName(): t for t in _all(project)}
    switched = None
    if was in left and not BACKUP.match(was):
        if gone: project.SetCurrentTimeline(left[was])          # retire 删之前切到了 keep 那条：切回用户原来看的
    else:
        to = next((k for k in keep if k in left), None)
        if to: project.SetCurrentTimeline(left[to]); switched = (was, to)
    ask = unknown(project, keep, d, known)
    return {'gone': gone, 'backups': sum(1 for n in gone if BACKUP.match(n)), 'new': new, 'ask': ask, 'switched': switched, 'folder': _leave_archive(project)}


def unknown(project, keep, d, known=()):
    """不认识的线：keep 之外、不是程序建的、用户没说过留着的。记进记录的 ask（审片台据此问用户），返回这份名单。"""
    data = load(d); known = set(known) | set(data['mine']); names = [t.GetName() for t in _all(project)]
    ask = [n for n in names if n not in keep and n not in data['user_keep'] and not is_mine(n, known, set(names))]
    if ask != data['ask']: data['ask'] = ask; save(d, data)
    return ask


def asking(d):
    """记录里待问用户的线（审片台页面读，不连达芬奇）。"""
    data = load(d)
    return [n for n in data['ask'] if n not in data['user_keep']]


def drop(resolve, project, keep, d, names, say=print):
    """用户点“收走”：names 里的线照 retire 导 DRT 再删（keep 里的不动），记进 mine。返回收掉的名字。"""
    keep = [k for k in keep if k]; names = [n for n in names if n not in keep]
    if not names: return []
    remember(d, *names)
    gone = retire(resolve, project, keep, d, set(names), only=names, say=say)
    data = load(d); data['ask'] = [n for n in data['ask'] if n not in gone]; save(d, data)
    return gone


def keep_user(d, names):
    """用户点“留着”：记进 user_keep，以后不再问。返回记下的名字。"""
    data = load(d)
    for n in names:
        if n and n not in data['user_keep']: data['user_keep'].append(n)
    data['ask'] = [n for n in data['ask'] if n not in data['user_keep']]; save(d, data)
    return list(names)


def unkeep_user(d, names):
    """撤销用户刚点的“留着”（2026-12-03）：从 user_keep 拿掉，放回要问的名单。返回放回去的名字。"""
    data = load(d); back = [n for n in names if n in data['user_keep']]
    data['user_keep'] = [n for n in data['user_keep'] if n not in back]
    data['ask'] += [n for n in back if n not in data['ask']]; save(d, data)
    return back


def _leave_archive(project):
    """媒体池的当前文件夹是 MCP 的 Archive 就切回根文件夹。切了返回 True。"""
    try:
        mp = project.GetMediaPool(); f = mp.GetCurrentFolder()
        if f and f.GetName() == ARCHIVE_BIN: return bool(mp.SetCurrentFolder(mp.GetRootFolder()))
    except Exception: pass
    return False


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
