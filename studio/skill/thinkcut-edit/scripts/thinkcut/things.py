# -*- coding: utf-8 -*-
"""统一事项栏（2026-12-03 用户：“意见、正在做的任务，还有动画这些东西，分散在各个角落里，要来回找……虽然在不同地方提出，但能集中在一起，又能分层次”；
看了设计稿后“全部同意 修改”。方案 internal/统一事项栏方案.md）。

一件事一张卡（事项）。不新建数据文件：页面要数据时（/api/data）把已有的东西按“为哪条做的”拼起来：
- 起点（卡的编号）：这一轮的审片标记 #12（以前轮次的只放进“已解决”）、其余栏目的项 动3 封2…、文稿意见 稿2、没挂到别处的子任务、用户改的字 改N、
  导航条文字／文稿定稿／开工／发布这几件交给 AI 的事、对话里 AI 最后一句带选项在等你选。
- 线（都是可选的，老数据没有就各成一张卡，和以前一样多）：项的 for（AI 发样张时 --for "#12"）、标记的 items（AI 回标记时 --item 动3）、子任务的 for。
- 卡的状态取它和挂着的东西里最要紧的：待你看 > 待发送 > AI 在改 > 已定；页面分成 等你看／待提交／AI 在做／已解决 四组。
只是给页面看的拼法：确认、提交 AI、回复都还走原来各自的接口。
"""
import re

LABEL = {'写稿': '文稿', '文案': '口播精剪', '口播试听': '要你听', '动画': '动画', '审核线': '审片', '导航文字': '导航条', '封面': '封面', '上传文案': '发布'}
RANK = {'待你看': 0, '待发送': 1, 'AI 在改': 2, '已定': 3}
GROUP = {'待你看': '等你看', '待发送': '待提交', 'AI 在改': 'AI 在做', '已定': '已解决'}
TLIVE = ('排队', '在做', '等达芬奇', '等渲染')
TASK_ST = {'等你看': '待你看', '出错': '待你看', '已中断': '待你看', '做完': '已定', '已停止': '已定'}
OTHER = {'导航条': ('审核线', '改了导航条上的字'), '定稿': ('写稿', '文稿定稿了，等 AI 往下做'), '开工': ('写稿', '按文稿开工'), '发布': ('上传文案', '存到蚁小二草稿')}


def mmss(t):
    try: t = float(t)
    except (TypeError, ValueError): return ''
    return f'{int(t // 60)}:{int(t % 60):02d}'


def line1(s, n=40):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    return s if len(s) <= n else s[:n - 1] + '…'


def _item_step(it, ust, send):
    ev = it.get('events') or []; last = ev[-1] if ev else {}; v = len(it.get('versions') or [])
    if ust == '待你看':
        if last.get('type') == 'reply': return '等你选' if it.get('opts') else 'AI 回了话'
        return f'AI 出了新版 v{v}' if v > 1 else 'AI 发来了，等你看'
    if ust == '待发送': return '你写了，还没提交'
    if ust == 'AI 在改': return 'AI 在改' if send == 'doing' else '已提交，等 AI 接手'
    return ''


def _marker_step(m, ust, send):
    if ust == '待你看':
        if m.get('status') == '问你': return 'AI 问你'
        n = len(m.get('touched') or []); return f'AI 改了 {n} 处' if n else ('AI 改了' if m.get('status') == '已改' else 'AI 说没改')
    if ust == '待发送': return '你写了，还没提交'
    if ust == 'AI 在改': return 'AI 在改' if send == 'doing' else '已提交，等 AI 接手'
    return ''


def build(d, messages=()):
    """d：/api/data 的页面数据（标记、board、tasks 都已算好 ustate）。返回事项列表（新的、要紧的在前，页面再分组）。"""
    bd = d.get('board') or {}; ids = (bd.get('send') or {}).get('ids') or {}; R = d.get('round')
    items = [x for x in bd.get('items') or [] if not x.get('撤回')]
    item_by = {x['id']: x for x in items}
    out = {}; owner = {}          # 卡编号 → 卡；零件编号 → 它挂在哪张卡上

    def card(cid, title, src, at, state, step, kind, old=False):
        c = {'id': cid, 'title': title or '（还没写字）', 'src': [src] if src else [], 'at': at or '', 'state': state, 'step': step, 'parts': [{'kind': kind, 'id': cid}], 'old': old}
        out[cid] = c; owner[cid] = cid; return c

    def merge(c, kind, pid, src, at, state, step):
        c['parts'].append({'kind': kind, 'id': pid}); owner[pid] = c['id']
        if src and src not in c['src']: c['src'].append(src)
        if (at or '') > c['at']: c['at'] = at
        if RANK.get(state, 9) < RANK.get(c['state'], 9) or not c['state']: c['state'] = state; c['step'] = step or c['step']
        elif state == c['state'] and step and at and at >= c['at']: c['step'] = step

    # 1 审片标记：这一轮有内容的；以前轮次的进“已解决”
    for m in d.get('markers') or []:
        has = (m.get('text') or '').strip() or m.get('frame') or m.get('imgs')
        if not has and m.get('round') != R: continue          # 这一轮刚记、还没写字的也给一张卡（页面在卡里写）
        cid = f"#{m['id']}"; cur = m.get('round') == R
        ust = (m.get('ustate') or '待发送') if cur else '已定'
        th = m.get('thread') or []
        at = max([m.get('at') or '', m.get('replied_at') or ''] + [x.get('at') or '' for x in th])
        card(cid, line1(m.get('text') or m.get('quote') or '（画面截图）'), ['审片', mmss(m.get('t'))], at, ust, _marker_step(m, ust, ids.get(cid)) if cur else '', '标记', old=not cur)

    # 2 文稿意见
    for n in (bd.get('writing') or {}).get('notes') or []:
        if not (n.get('text') or '').strip(): continue
        ust = n.get('ustate') or '已定'; cid = n.get('nid') or f"稿{n['id']}"
        th = n.get('thread') or []; at = max([n.get('at') or ''] + [x.get('at') or '' for x in th])
        step = {'待你看': 'AI 问你' if n.get('status') == '问你' else 'AI 给了改写，去文稿采纳', '待发送': '你写了，还没提交', 'AI 在改': 'AI 在改写'}.get(ust, '')
        card(cid, line1(n['text']), ['文稿', n.get('field') or ('全文' if n.get('scope') == '全文' else '选段')], at, ust, step, '文稿意见')

    # 3 其余栏目的项（先起点，再按 for 挂到别的卡上）
    def item_src(it):
        a = (it.get('versions') or [{}])[-1].get('anim') or {}
        return [LABEL.get(it['column'], it['column']), '、'.join(a.get('shots') or []) or it['id']]
    def item_at(it): return max([x.get('at') or '' for x in it.get('events') or []] or [it.get('created') or ''])
    claimed = {}
    for m in d.get('markers') or []:
        for x in m.get('items') or []: claimed.setdefault(x, f"#{m['id']}")
    for it in items:
        if it['column'] == '审核线': continue
        tgt = it.get('for') or claimed.get(it['id'])
        if tgt: claimed[it['id']] = tgt
    for it in items:
        if it['column'] == '审核线' or it['id'] in claimed: continue
        ust = it.get('ustate') or '待你看'
        card(it['id'], line1(it.get('title')), item_src(it), item_at(it), ust, _item_step(it, ust, ids.get(it['id'])), '项')
    pend = [it for it in items if it['id'] in claimed]
    for _ in range(4):                                   # 链：动4 for 动3、动3 for #12
        left = []
        for it in pend:
            root = owner.get(claimed[it['id']])
            if not root: left.append(it); continue
            ust = it.get('ustate') or '待你看'
            merge(out[root], '项', it['id'], item_src(it), item_at(it), ust, _item_step(it, ust, ids.get(it['id'])))
        if len(left) == len(pend): break
        pend = left
    for it in pend:                                      # 写的 for 找不到（那条删了）：自己成一张
        ust = it.get('ustate') or '待你看'
        card(it['id'], line1(it.get('title')), item_src(it), item_at(it), ust, _item_step(it, ust, ids.get(it['id'])), '项')

    # 4 子任务
    for t in d.get('tasks') or []:
        st = t.get('state') or ''
        ust = 'AI 在改' if st in TLIVE else TASK_ST.get(st, '已定')
        if t.get('ok') and st not in TLIVE: ust = '已定'                     # 用户点了“✓ 可以”（2026-12-03）
        step = (t.get('step') or ('排队' if st == '排队' else '正在开始…')) if st in TLIVE else ('出错：' + line1(t.get('error'), 30) if st == '出错' else st)
        at = t.get('ended') or t.get('started') or t.get('created') or ''
        src = ['子任务', t.get('title') or '']
        root = owner.get(t.get('for') or '')
        if root: merge(out[root], '子任务', t['id'], src, at, ust, step)
        else:
            c = card('T:' + t['id'], line1(t.get('want') and f"{t.get('title')}：{t['want']}" or t.get('title')), src, at, ust, step, '子任务')
            col = LABEL.get(t.get('column') or '')
            if col: c['src'].insert(0, [col, ''])

    # 5 用户改的字、交给 AI 的几件事
    for e in bd.get('edits') or []:
        if e.get('handled'): continue
        s = ids.get(e['id']); ust = '待发送' if s == 'unsent' else 'AI 在改' if s else '已定'
        if ust == '已定': continue
        card(e['id'], f"改了{LABEL.get(e.get('column'), e.get('column'))}的{ {'description': '简介', 'tags': '标签'}.get(e.get('field'), e.get('field'))}",
             [LABEL.get(e.get('column'), e.get('column') or ''), ''], e.get('at'), ust, '你改的，还没提交' if ust == '待发送' else '已提交', '改字')
    for k, (col, title) in OTHER.items():
        s = ids.get(k)
        if not s or k in out: continue
        ust = '待发送' if s == 'unsent' else 'AI 在改'
        card(k, title, [LABEL[col], ''], '', ust, '还没提交' if ust == '待发送' else ('AI 在做' if s == 'doing' else '已提交，等 AI 接手'), '栏目')

    # 6 对话里 AI 最后一句给了选项、你还没回
    ms = [x for x in messages or [] if x.get('role') in ('me', 'ai')]
    if ms and ms[-1].get('role') == 'ai' and ms[-1].get('options') and ms[-1].get('state') == '完成':
        m = ms[-1]
        c = card('C:' + str(m.get('id') or ''), line1(m.get('text') or 'AI 问你', 120), ['对话', ''], m.get('ended') or m.get('at') or '', '待你看', '等你选', '对话')
        c['opts'] = list(m['options'])[:6]

    res = list(out.values())
    mk = {f"#{m['id']}": m for m in d.get('markers') or []}; tk = {'T:' + t['id']: t for t in d.get('tasks') or []}; tk.update({t['id']: t for t in d.get('tasks') or []})
    shots = d.get('shots') or []
    for c in res: c['times'] = times_of(c, mk, item_by, tk, shots, d.get('dur') or 0)
    for c in res: c['group'] = GROUP.get(c['state'], '待提交')
    res.sort(key=lambda c: c['at'], reverse=True)                 # 新的在前
    res.sort(key=lambda c: (RANK.get(c['state'], 9), c['old']))       # 再按要紧（稳定排序，组内照旧新的在前）
    return res


# ---------- 卡上的“▶ 达芬奇 m:ss”（2026-12-03 用户：“这里应该能定位到达芬奇那一帧，这样我好直接在审片里看他做得对不对，现在我没法定位他”） ----------
# 时间先用结构化的：标记的 t／touched、项的 where（--publish/--reply --where）、动画样张的镜头在 分镜.json 的起止、子任务的 where（task where）；
# 老数据没有就从 AI 的回话文字里认 “m:ss”“m:ss.s–m:ss.s”兜底（“16:9”“4:3”这种秒位不是两位的不算）。
TIME = re.compile(r'(?<![\d:.])(\d{1,2}):([0-5]\d(?:\.\d+)?)(?:\s*(?:[–\-~至到]|播到)\s*(\d{1,2}):([0-5]\d(?:\.\d+)?))?(?![\d:])')


def text_times(*texts):
    out = []
    for t in texts:
        for m in TIME.finditer(str(t or '')):
            a = int(m[1]) * 60 + float(m[2]); b = int(m[3]) * 60 + float(m[4]) if m[3] else a
            if b < a: a, b = b, a
            out.append({'a': round(a, 2), 'b': round(b, 2)})
    return out


def _where(x):
    return [{'a': round(float(w['a']), 2), 'b': round(float(w.get('b', w['a'])), 2)} for w in x or [] if isinstance(w, dict) and 'a' in w]


def times_of(c, mk, items, tasks, shots, dur=0):
    got = []
    for p in c['parts']:
        if p['kind'] == '标记' and p['id'] in mk:
            m = mk[p['id']]; t = m.get('t')
            if t is not None: got.append({'a': round(float(t), 2), 'b': round(float(m.get('t_end') or t), 2)})
            tw = _where(m.get('touched'))
            got += tw or text_times(m.get('reply'), *[x.get('text') for x in m.get('thread') or [] if x.get('who') == 'AI'])
        elif p['kind'] == '项' and p['id'] in items:
            it = items[p['id']]; vs = it.get('versions') or [{}]; v = vs[-1]
            w = _where(v.get('where')) + [x for e in it.get('events') or [] if e.get('type') == 'reply' for x in _where(e.get('where'))]
            ids = (v.get('anim') or {}).get('shots') or []
            w += [{'a': round(x['a'], 2), 'b': round(x['b'], 2)} for x in shots if x.get('id') in ids and x.get('kind') != '实拍']
            got += w or text_times(v.get('note'), *[e.get('text') for e in it.get('events') or [] if e.get('type') == 'reply'])
        elif p['kind'] == '子任务' and p['id'] in tasks:
            t = tasks[p['id']]; got += _where(t.get('where')) or text_times(t.get('summary'))
    out = []
    for x in sorted(got, key=lambda x: (x['a'], -x['b'])):
        if dur and x['a'] > dur + 1: continue
        if any(abs(x['a'] - y['a']) < 0.3 and abs(x['b'] - y['b']) < 0.3 for y in out): continue
        if x['a'] == x['b'] and any(y['a'] - 0.3 <= x['a'] <= y['b'] + 0.3 and y['a'] != y['b'] for y in out + got): continue   # 落在一段里面的单个时间点不重复列
        out.append(x)
    return out[:12]


def counts(things):
    out = {'等你看': 0, 'AI 在做': 0, '待提交': 0, '已解决': 0}
    for c in things: out[c['group']] = out.get(c['group'], 0) + 1
    return out
