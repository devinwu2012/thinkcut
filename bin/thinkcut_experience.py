#!/usr/bin/env python3
"""我的经验：每个人（每个 IP）自己积累的剪辑经验，和程序分开存（2026-11-30 用户：“每个人总结的剪辑方式和方法就是千人千面……每个人都迭代自己的 ThinkCut”）。

放哪：用户配置档 <用户配置档>/<IP>/经验.md（和 规矩.md 放一起；程序更新不碰，换电脑把配置档整个带走就行）。随程序发的 示例IP 也写在用户配置档那份，不写进程序文件夹。
长什么样（可以手改，格式照这个）：一条一节——
    ## E001 口播节奏 · 启用
    气口超过 0.3 秒一律剪掉。
    - 来源：990101 某期题目（2026-11-30）
    - 依据：用户原话“气口不干净”
    - 回查：2026-12-02 261202 某某：生效
状态：启用（AI 每次开工读）／停用（留着不读）／已删（文件里还在，改回启用就恢复）。

收尾复盘（项目里）：用户在对话里说复盘 → AI 读这个项目的 反馈记录.md、对话和改动，写出经验候选
<项目>/02_制作/复盘/经验候选.json（review-write 命令，检查格式），每条分 偏好（只影响自己，采纳后写进 经验.md）和 程序问题（bug、缺功能）；
AI 在对话里把候选逐条念给用户，用户说采纳／改一下再采纳／不要，AI 用 review-decide --user-ok "用户原话" 带原话记（2026-12-06 起，不带原话不记）。程序问题采纳后：作者这台（程序文件夹里有 internal/）写成反馈单交进 internal/经验/待审/；
别人电脑上（公开版）写一份去掉片名、路径、邮箱的“反馈给作者”草稿放在项目里，发不发用户自己定，程序不自动发任何东西。
回查：复盘时 AI 顺带标出已采纳的经验这次 生效／又出问题／没用到，review-show 时写进那条经验的“回查”记录。

命令（给 AI 和人用；只用 Python 3.9 标准库）：
  python3 bin/thinkcut_experience.py list [--ip 名字 | --project 项目文件夹] [--all]     看经验（默认只看启用的）
  python3 bin/thinkcut_experience.py review-write <项目文件夹> <候选.json>                 复盘：交经验候选（检查格式，用户定过的不动）
  python3 bin/thinkcut_experience.py review-show <项目文件夹>                              看这个项目的经验候选和用户定了没有
  python3 bin/thinkcut_experience.py review-decide <项目文件夹> <C编号> adopt|drop|undo --user-ok "用户原话" [--text 改过的规矩] [--cat 类别]
                                                                                           记用户对一条候选的决定（必须带用户原话）
  python3 bin/thinkcut_experience.py export [--ip 名字] [--out 文件]                       导出（只导启用的，去掉片名、来源、路径、邮箱）
  python3 bin/thinkcut_experience.py import <文件> [--ip 名字]                             导入别人的经验（同一句不重复加）
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import thinkcut_config as C  # noqa: E402

FILE = '经验.md'
STATES = ('启用', '停用', '已删')
CATS = ('口播节奏', '字幕', 'B-roll', '动画', '导航条', '花字音效', '封面', '文案', '发布文案', '沟通', '其他')
KINDS = ('偏好', '程序问题')
RESULTS = ('生效', '又出问题', '没用到')
CAND = Path('02_制作') / '复盘' / '经验候选.json'
DRAFT = Path('02_制作') / '复盘' / '反馈给作者_草稿.md'
HEAD = re.compile(r'^##\s+(E\d+)\s+(.+?)\s*·\s*(启用|停用|已删)\s*$')
MAX_NOTE = 80                     # 提示里最多带几条（多了 AI 也看不过来；按编号从新到旧取）


def now(): return time.strftime('%Y-%m-%d %H:%M:%S')


def today(): return time.strftime('%Y-%m-%d')


# ---------- 经验.md 读写 ----------
def which(ip=None, project=None):
    return C.which_ip(ip, project)


def path(ip):
    """这个 IP 的经验文件：永远在用户配置档里（示例IP 也是：程序文件夹的 profiles/ 会被更新覆盖）。"""
    return C.user_dir() / ip / FILE


def parse(text):
    """经验.md 的文字 → 条目列表。认不出的行忽略（开头的说明、空行）。"""
    out, cur = [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = HEAD.match(line)
        if m:
            cur = {'id': m[1], 'cat': m[2].strip(), 'state': m[3], 'text': '', 'src': '', 'why': '', 'checks': []}
            out.append(cur); continue
        if cur is None or not line.strip(): continue
        s = line.strip()
        if s.startswith('- 来源：'): cur['src'] = s[5:].strip()
        elif s.startswith('- 依据：'): cur['why'] = s[5:].strip()
        elif s.startswith('- 回查：'): cur['checks'].append(s[5:].strip())
        elif s.startswith('#'): cur = None
        elif not s.startswith('- '): cur['text'] = (cur['text'] + ' ' + s).strip() if cur['text'] else s
    return [e for e in out if e['text']]


def render(ip, entries):
    lines = [f'# 我的经验（IP：{ip}）', '',
             '> ThinkCut 读写这份文件：一条一节，标题行“## 编号 类别 · 启用／停用／已删”，下面第一行是规矩（一句能照做的话），再下面是来源、依据、回查。'
             '可以手改，格式照这个。AI 每次开工读“启用”的条目，和 规矩.md、技能说明冲突时以这里为准。程序更新不碰这份文件。', '']
    for e in entries:
        lines += [f"## {e['id']} {e['cat']} · {e['state']}", e['text']]
        if e.get('src'): lines.append(f"- 来源：{e['src']}")
        if e.get('why'): lines.append(f"- 依据：{e['why']}")
        lines += [f'- 回查：{c}' for c in e.get('checks') or []]
        lines.append('')
    return '\n'.join(lines)


def load(ip):
    f = path(ip)
    try: return parse(f.read_text(encoding='utf-8'))
    except OSError: return []


def save(ip, entries):
    f = path(ip); f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f'.{FILE}.{os.getpid()}.{os.urandom(3).hex()}.tmp')
    tmp.write_text(render(ip, entries), encoding='utf-8'); os.replace(tmp, f)
    return f


def _norm(s): return re.sub(r'[\s，。,.；;！!？?“”"\'、]+', '', str(s or ''))


def _clean(s, n=300):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    if not s: raise ValueError('规矩不能空着')
    return s[:n]


def _cat(c):
    c = str(c or '').strip() or '其他'
    if c not in CATS: raise ValueError(f'类别只能是：{"、".join(CATS)}（给的是“{c}”）')
    return c


def add(ip, text, cat='其他', src='', why='', state='启用'):
    """加一条；同一句（去掉标点空格后一样）已经有了就不重复加，已删／停用的重新启用。返回那一条。"""
    text = _clean(text); cat = _cat(cat); entries = load(ip)
    for e in entries:
        if _norm(e['text']) == _norm(text):
            if e['state'] != '启用' and state == '启用': e['state'] = '启用'; save(ip, entries)
            return e
    n = max([int(e['id'][1:]) for e in entries] or [0]) + 1
    e = {'id': f'E{n:03d}', 'cat': cat, 'state': state, 'text': text, 'src': str(src or '').strip(), 'why': re.sub(r'\s+', ' ', str(why or '')).strip()[:300], 'checks': []}
    entries.append(e); save(ip, entries)
    return e


def edit(ip, eid, text=None, cat=None, state=None):
    """改一条：规矩文字、类别、状态（启用／停用／已删；已删＝文件里还在，改回启用就恢复）。"""
    entries = load(ip)
    for e in entries:
        if e['id'] == eid:
            if text is not None: e['text'] = _clean(text)
            if cat is not None: e['cat'] = _cat(cat)
            if state is not None:
                if state not in STATES: raise ValueError(f'状态只能是：{"、".join(STATES)}')
                e['state'] = state
            save(ip, entries); return e
    raise ValueError(f'没有这条经验：{eid}')


def purge(ip, eid, box=None):
    """把一条“已删”的彻底拿出经验.md：整份文件先拷一份进回收站（不永久删），再去掉这一条。"""
    entries = load(ip); hit = [e for e in entries if e['id'] == eid]
    if not hit: raise ValueError(f'没有这条经验：{eid}')
    if hit[0]['state'] != '已删': raise ValueError('先删除（变成“已删”）再清出文件')
    box = Path(box) if box else C.load(ip=ip).path('回收站')
    if not box.is_dir(): raise ValueError(f'回收站 {box} 不在（硬盘没接上？），没动')
    dst = box / 'ThinkCut配置档' / f'{ip}_经验_{time.strftime("%Y%m%d-%H%M%S")}.md'; dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path(ip), dst)
    save(ip, [e for e in entries if e['id'] != eid])
    return dst


def check(ip, eid, line):
    """在一条经验的“回查”里记一笔（复盘时 AI 标的 生效／又出问题／没用到）；同一行不重复记。"""
    entries = load(ip)
    for e in entries:
        if e['id'] == eid:
            if line not in e['checks']: e['checks'].append(line); save(ip, entries)
            return True
    return False


def enabled(ip): return [e for e in load(ip) if e['state'] == '启用']


VISUAL_GUIDE = ('仅就新做的建模、动画与实拍标注，旧 IP 规矩和导入经验里的审美、工具、样张流程供参考，'
                '按口播、实拍与观看场景选，可直接用实拍。用户明确指定、手改和锁定内容优先，单镜要求只改该镜。'
                '事实、物理、隐私、可读性、导出和发布审批照旧。')


def note(ip=None, project=None):
    """给 AI 开工时读的一段：这个 IP 的规矩在哪，加上启用的经验全文。拿不到配置（没有这个 IP）就给空字符串。"""
    try: cfg = C.load(ip, project)
    except SystemExit: return ''
    rules = cfg.rules_file; es = enabled(cfg.ip)
    head = (f'这个 IP「{cfg.ip}」的规矩和用户自己积累的经验（每次开工先看）：IP 规矩全文 {rules}' + ('，开工前先读' if rules.is_file() else '（还没写）')
            + f'；用户采纳过的经验在 {path(cfg.ip)}，')
    if not es: return head + '现在还没有启用的条目。\n' + VISUAL_GUIDE
    pick = es[-MAX_NOTE:]
    def line(e):
        old = e['cat'] == '动画' and e.get('src', '').startswith('导入：')
        prefix = '旧例，仅画法可选，事实与安全照查' if old else e['cat']
        return f"  · [{prefix}] {e['text']}（{e['id']}）"
    body = '\n'.join(map(line, pick))
    more = f'（共 {len(es)} 条，这里列最新 {len(pick)} 条，全部见那个文件）' if len(es) > len(pick) else ''
    return head + f'启用的 {len(es)} 条如下{more}。除旧例的画法外，与技能说明冲突时以这些经验为准：\n' + body + '\n' + VISUAL_GUIDE


# ---------- 去隐私（导出、给作者的草稿） ----------
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
APATH = re.compile(r'(?:~|/(?:Volumes|Users|private|tmp|var|home|mnt))(?:/[^\s，。；、“”"\'（）()]*)+')
PROJ = re.compile(r'\b\d{6}[ _][^\s，。；、“”"\'（）()]+')


def scrub(text, names=()):
    """去掉邮箱、本机路径、“6 位编号 题目”样子的项目名，和给的名字（IP 名、反馈人、项目题目）。"""
    s = EMAIL.sub('［邮箱］', str(text or '')); s = APATH.sub('［路径］', s); s = PROJ.sub('某项目', s)
    for n in sorted({str(x).strip() for x in names if x and len(str(x).strip()) >= 2}, key=len, reverse=True):
        s = s.replace(n, '某某')
    return s


def _names(ip, project=None):
    out = [ip]
    try: out.append(C.load(ip=ip).get('反馈人', ''))
    except SystemExit: pass
    if project:
        d, meta = C.project_meta(project)
        if d: out += [d.name, meta.get('title') or '', meta.get('name') or '']
    return out


def export(ip):
    """导出给别人当起点：只导启用的，只留类别和规矩；来源、依据、回查都不带，规矩里的项目名、路径、邮箱、IP 名去掉。"""
    names = _names(ip)
    es = [{'id': f'E{i:03d}', 'cat': e['cat'], 'state': '启用', 'text': scrub(e['text'], names), 'src': '', 'why': '', 'checks': []} for i, e in enumerate(enabled(ip), 1)]
    text = render('（导出）', es)
    return text.replace('# 我的经验（IP：（导出））', f'# 我的经验（从 ThinkCut 导出，{today()}；来源和项目名已去掉）', 1)


def import_text(ip, text, src=''):
    """导入：认 经验.md 的格式；已删的不导；同一句不重复加。返回 (加了几条, 跳过几条)。"""
    got = [e for e in parse(text) if e['state'] != '已删']
    if not got: raise ValueError('这份文件里没认出经验条目（要是“## E001 类别 · 启用”下面一行规矩的格式）')
    have = {_norm(e['text']) for e in load(ip)}; added = 0
    for e in got:
        if _norm(e['text']) in have: continue
        cat = e['cat'] if e['cat'] in CATS else '其他'
        add(ip, e['text'], cat, src=f'导入{("：" + src) if src else ""}（{today()}）', state=e['state'])
        have.add(_norm(e['text'])); added += 1
    return added, len(got) - added


def export_file(ip):
    """导出到 <用户配置档>/<IP>/导出/我的经验_日期.md（给人拿去发）。"""
    d = path(ip).parent / '导出'; d.mkdir(parents=True, exist_ok=True)
    f = d / f'我的经验_{time.strftime("%Y%m%d-%H%M%S")}.md'; f.write_text(export(ip), encoding='utf-8')
    return f


# ---------- 项目里的复盘：经验候选 ----------
def project_root(project):
    d = C.find_project(project)
    if not d: raise ValueError(f'不是项目文件夹（往上找不到 项目.json）：{project}')
    return d


def cand_file(project): return project_root(project) / CAND


def cand_load(project):
    try: d = json.loads(cand_file(project).read_text(encoding='utf-8'))
    except (OSError, ValueError): d = {}
    if not isinstance(d, dict): d = {}
    d.setdefault('items', []); d.setdefault('checks', [])
    return d


def cand_save(project, d):
    f = cand_file(project); f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f'.{f.name}.{os.getpid()}.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8'); os.replace(tmp, f)


def review_write(project, data):
    """AI 交复盘结果：{"items":[{"kind":"偏好|程序问题","cat":"口播节奏…","text":"一句能照做的规矩／问题","why":"依据（用户原话）"}],
    "checks":[{"eid":"E001","result":"生效|又出问题|没用到","note":"一句依据"}]}。
    用户已经定过（采纳／不要）的候选不动；还没定的整批换成这次的；同一句已经在候选里或已采纳进经验的跳过。返回 (加了几条, 回查几条)。"""
    if not isinstance(data, dict): raise ValueError('要是 {"items": [...], "checks": [...]}')
    items = data.get('items') or []; checks = data.get('checks') or []
    if not isinstance(items, list) or not isinstance(checks, list): raise ValueError('items、checks 要是列表')
    ip = which(project=project); have = {_norm(e['text']) for e in load(ip) if e['state'] != '已删'}
    d = cand_load(project); keep = [x for x in d['items'] if x.get('state') != '待定']
    seen = {_norm(x['text']) for x in keep} | have
    n = max([int(str(x.get('id', 'C0'))[1:] or 0) for x in d['items']] or [0])
    new = []
    for i, x in enumerate(items, 1):
        if not isinstance(x, dict): raise ValueError(f'第 {i} 条要是 {{kind, cat, text, why}}')
        kind = str(x.get('kind') or '').strip()
        if kind not in KINDS: raise ValueError(f'第 {i} 条 kind 只能是 偏好／程序问题（给的是“{kind}”）')
        text = _clean(x.get('text')); cat = _cat(x.get('cat'))
        if _norm(text) in seen: continue
        seen.add(_norm(text)); n += 1
        new.append({'id': f'C{n}', 'kind': kind, 'cat': cat, 'text': text, 'why': re.sub(r'\s+', ' ', str(x.get('why') or '')).strip()[:400], 'state': '待定', 'at': now()})
    ids = {e['id'] for e in load(ip)}; ck = []
    for i, x in enumerate(checks, 1):
        if not isinstance(x, dict) or x.get('eid') not in ids: raise ValueError(f'回查第 {i} 条的 eid 不是已有的经验编号（{"、".join(sorted(ids)) or "现在一条都没有"}）')
        if x.get('result') not in RESULTS: raise ValueError(f'回查第 {i} 条 result 只能是 {"／".join(RESULTS)}')
        ck.append({'eid': x['eid'], 'result': x['result'], 'note': re.sub(r'\s+', ' ', str(x.get('note') or '')).strip()[:200], 'applied': False})
    d['items'] = keep + new; d['checks'] = ck or d['checks']; d['at'] = now(); d['ip'] = ip
    cand_save(project, d)
    return len(new), len(ck)


def apply_checks(project):
    """把 AI 标的回查写进经验条目（读复盘数据时做；记过的不再记）。返回记了几条。"""
    d = cand_load(project); todo = [c for c in d['checks'] if not c.get('applied')]
    if not todo: return 0
    ip = d.get('ip') or which(project=project); name = project_root(project).name; n = 0
    for c in todo:
        line = f"{today()} {name}：{c['result']}" + (f"（{c['note']}）" if c.get('note') else '')
        if check(ip, c['eid'], line): n += 1
        c['applied'] = True
    cand_save(project, d)
    return n


def info(project):
    """这个项目的复盘：候选、回查、这个 IP 启用的经验有几条（读的时候顺手把回查写进经验）。"""
    try: d = cand_load(project)
    except ValueError: return None
    if d['checks']:
        try: apply_checks(project)
        except (OSError, ValueError): pass
        d = cand_load(project)
    ip = d.get('ip') or which(project=project)
    return {'items': d['items'], 'checks': d['checks'], 'at': d.get('at'), 'prompted': bool(d.get('prompted')), 'ip': ip,
            'enabled': len(enabled(ip)), 'file': str(path(ip)), 'cats': list(CATS), 'author': author_side()}


def author_side(program=None):
    """作者这台：程序文件夹里有 internal/经验/（开发版、内部版）。公开版没有。"""
    return (Path(program or C.PROGRAM) / 'internal' / '经验').is_dir()


def decide(project, cid, action, text=None, cat=None, program=None, user_said=None):
    """用户在对话里说的决定：adopt（采纳，text/cat 给了就是“改一下再采纳”）／drop（不要）／undo（撤回，回到待定；采纳进经验的那条标已删）。
    user_said：用户说这句话的原话（必须有，逐字记进候选的 user_said；AI 不能替用户定）。返回 {'item': …, 'msg': 给用户看的一句}。"""
    said = str(user_said or '').strip()
    if not said: raise ValueError('采纳／不要由用户定：把这条候选念给用户，用户说了再用 --user-ok "用户原话" 记（逐字照抄，不是 AI 的转述）')
    d = cand_load(project); it = next((x for x in d['items'] if x.get('id') == cid), None)
    if not it: raise ValueError('没有这条候选：先 review-show 看编号')
    it['user_said'] = said
    ip = d.get('ip') or which(project=project); root = project_root(project); msg = ''
    if action == 'adopt':
        if it['state'] != '待定': raise ValueError('这条已经定过了')
        if text is not None: it['text'] = _clean(text)
        if cat is not None: it['cat'] = _cat(cat)
        if it['kind'] == '偏好':
            e = add(ip, it['text'], it['cat'], src=f'{root.name}（{today()}）', why=it.get('why', ''))
            it['eid'] = e['id']; msg = f"记进了我的经验（{e['id']}），以后 AI 开工都会照做"
        else:
            f = report_issue(project, it, program); it['report'] = str(f['file']); msg = f['msg']
        it['state'] = '已采纳'
    elif action == 'drop':
        if it['state'] != '待定': raise ValueError('这条已经定过了')
        it['state'] = '不要'; msg = '不要这条'
    elif action == 'undo':
        if it.get('eid'):
            try: edit(ip, it['eid'], state='已删')
            except ValueError: pass
        it['state'] = '待定'; it.pop('eid', None); msg = '撤回了，回到待定'
    else: raise ValueError(f'不认识的操作：{action}')
    it['decided'] = now(); cand_save(project, d)
    return {'item': it, 'msg': msg}


def report_issue(project, it, program=None):
    """程序问题：作者这台写进项目里的复盘反馈单并交到 internal/经验/待审/（同一个项目一张，后采纳的追加）；别处写去隐私的“反馈给作者”草稿。"""
    root = project_root(project); ip = which(project=project); prog = Path(program or C.PROGRAM)
    items = [x for x in cand_load(project)['items'] if x['kind'] == '程序问题' and (x['state'] == '已采纳' or x['id'] == it['id'])]
    if author_side(prog):
        try: who = C.load(project=root).get('反馈人', '') or '用户'
        except SystemExit: who = '用户'
        name = f'{today()}_{root.name}_复盘_反馈单_{who}.md'
        src = root / '02_制作' / '反馈单' / name; src.parent.mkdir(parents=True, exist_ok=True)
        body = [f'# 反馈单：{root.name} 复盘里的程序问题（{today()}）', f'反馈人：{who}   来源会话：对话复盘   项目目录：{root}',
                '以下是复盘时 AI 列出、用户在对话里说采纳的程序问题（用户逐条听过，原话见各条）。', '', '## 问题']
        for i, x in enumerate(items, 1):
            body += [f"### 新{i}. {x['text']}（{x['cat']}）", f"- 依据：{x.get('why') or '无'}", f"- 用户定的：在对话复盘里采纳（{x.get('user_said') or (it.get('user_said') if x['id'] == it['id'] else '') or '原话没记'}）", '']
        src.write_text('\n'.join(body), encoding='utf-8')
        box = prog / 'internal' / '经验' / '待审'; box.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, box / name)                                       # 同一个项目一张：后采纳的覆盖成全的那份
        return {'file': box / name, 'msg': '交给了架构审查（internal/经验/待审/）'}
    names = _names(ip, root)
    body = ['# 给 ThinkCut 作者的反馈（草稿）', '',
            f'> 由 ThinkCut 复盘生成（{today()}）。已去掉片名、本机路径、邮箱；发不发、发给谁由你自己定，程序不会自动发送。可以贴到 GitHub Issues。', '']
    for i, x in enumerate(items, 1):
        body += [f"## {i}. {scrub(x['text'], names)}（{x['cat']}）", f"- 发生了什么：{scrub(x.get('why') or '（没写）', names)}", '']
    f = root / DRAFT; f.parent.mkdir(parents=True, exist_ok=True); f.write_text('\n'.join(body), encoding='utf-8')
    return {'file': f, 'msg': f'写进了“反馈给作者”草稿（{DRAFT}），发不发你自己定'}


# ---------- 命令行 ----------
def main(argv=None):
    ap = argparse.ArgumentParser(description='我的经验：每个 IP 自己积累的剪辑经验')
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('list'); p.add_argument('--ip'); p.add_argument('--project'); p.add_argument('--all', action='store_true')
    p = sp.add_parser('review-write'); p.add_argument('project'); p.add_argument('file')
    p = sp.add_parser('review-show'); p.add_argument('project')
    p = sp.add_parser('review-decide'); p.add_argument('project'); p.add_argument('cid'); p.add_argument('action', choices=['adopt', 'drop', 'undo'])
    p.add_argument('--user-ok', dest='user_ok', help='必须带：用户在对话里说的原话'); p.add_argument('--text'); p.add_argument('--cat')
    p = sp.add_parser('export'); p.add_argument('--ip'); p.add_argument('--out')
    p = sp.add_parser('import'); p.add_argument('file'); p.add_argument('--ip')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'list':
            ip = which(a.ip, a.project); es = load(ip) if a.all else enabled(ip)
            print(f'IP：{ip}　经验文件：{path(ip)}（{"全部" if a.all else "启用的"} {len(es)} 条）')
            for e in es: print(f"{e['id']} [{e['cat']}]{'' if e['state'] == '启用' else '（' + e['state'] + '）'} {e['text']}")
            return 0
        if a.cmd == 'review-write':
            data = json.loads(Path(a.file).read_text(encoding='utf-8'))
            n, k = review_write(a.project, data)
            print(f'已交经验候选 {n} 条、回查 {k} 条：{cand_file(a.project)}。在对话里把候选逐条念给用户，用户说采纳／不要后，用 review-decide <项目> <编号> adopt|drop --user-ok "用户原话" 记。')
            return 0
        if a.cmd == 'review-decide':
            r = decide(a.project, a.cid, a.action, a.text, a.cat, user_said=a.user_ok)
            print(f"{a.cid}：{r['msg']}"); return 0
        if a.cmd == 'review-show':
            info(a.project); d = cand_load(a.project)
            for x in d['items']: print(f"{x['id']} {x['state']} {x['kind']} [{x['cat']}] {x['text']}")
            for c in d['checks']: print(f"回查 {c['eid']}：{c['result']} {c.get('note', '')}")
            if not d['items'] and not d['checks']: print('这个项目还没复盘过')
            return 0
        if a.cmd == 'export':
            ip = which(a.ip); text = export(ip)
            if a.out: Path(a.out).write_text(text, encoding='utf-8'); print(f'已导出到 {a.out}')
            else: print(text)
            return 0
        if a.cmd == 'import':
            ip = which(a.ip); n, skip = import_text(ip, Path(a.file).read_text(encoding='utf-8'), Path(a.file).stem)
            print(f'导入了 {n} 条，跳过 {skip} 条（已经有的）：{path(ip)}'); return 0
    except (ValueError, OSError) as e:
        print(f'停止：{e}', file=sys.stderr); return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
