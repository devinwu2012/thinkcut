# -*- coding: utf-8 -*-
"""子任务（2026-12-01 用户：“应该是并行，然后有一个总的会话来管理其他的子会话，也可以在这个对话里看到；封面本身可以独立于这些上下文来开始干，没必要占着整个上下文”；
“以效率和速度为先”）。

- 项目的对话栏还是一个，是总对话（chat.Chat kind='project'，和“提交 AI”同一条会话）。长活（封面、动画、导航条、B-roll、写简介标签……）各开一个子任务：
  每个子任务是一段 kind='task' 的 Chat——独立的后台 AI 进程、自己的会话号，不带总对话历史，只拿项目文件、我的经验和这一步的固定流程（ask()），几件同时跑。
- 存放：<审片台数据>/审片工作台/子任务/<yymmdd-HHMMSS-6位>/（任务.json：种类、要求、状态、会话号；对话.json：这个子任务自己的对话）。贴的图和总对话放一处。
- 卡片状态：排队（超了并发上限）／在做／等达芬奇（排队等写入锁）／等渲染（排队等渲染闸门）／等你看（做完、发到栏目等你看或要你选）／做完／出错／已停止。
- 并发：AI 子任务同时最多 engine.task_limit() 个（默认 逻辑核数/2），多的排队按先后开；CPU 重的渲染另有闸门（bin/render_gate.py，engine.render_slots()）。
  达芬奇写入走同一把写入锁，后台 AI 里拿不到就排队等（resolve.dv_wait、davinci_mcp_guard.acquire），等的时候写 等达芬奇.json，卡片上显示。
- 做完：总对话里出一句结果（note，带“打开子任务”），并记进总对话的 task_news，总管 AI 下一句话里补上（news_for_prompt）。
- 收时间线（tidy）：大家共用一个 TidyGroup——第一个开始时记一份时间线，最后一个做完才收一次，达芬奇被别人写着就等它写完再收（不和别的写入并发，也不收走别人做到一半新建的线）。
- 开子任务的入口：封面栏、动画栏“开始做…”按钮、导航条按钮、发布栏“开始写发布文案”“让 AI 写发布文案”“让 AI 出各平台标题”（页面，只收页面的）；总管 AI 跑 thinkcut_edit.py task start（写一张请求单，审片台服务接）。
"""
import contextlib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from . import chat, engine

DIR = '子任务'
REQ = '请求'                       # 总管 AI 用命令行开子任务：请求单放这里，审片台服务接
NAME = re.compile(r'^\d{6}-\d{6}-[0-9a-f]{6}$')
WAIT_DV, WAIT_RENDER = '等达芬奇.json', '等渲染.json'
TITLE = {'封面': '做封面', '动画': '做动画', '导航条': '出章节导航条', 'B-roll': '配 B-roll', '简介标签': '写发布文案', '各平台标题': '出各平台标题', '其他': '子任务'}
COLUMN = {'封面': '封面', '动画': '动画', '导航条': '审核线', 'B-roll': '审核线', '简介标签': '上传文案', '各平台标题': '上传文案'}      # 做完去哪一栏看
LIVE = ('排队', '在做')
OWN_COL = ('封面', '上传文案')      # 这些栏的子任务不进事项，在栏里显示进度（task.trace）


def now(): return time.strftime('%Y-%m-%d %H:%M:%S')


def live_step(talk):
    """一段对话（子任务的、或项目总对话）正在做哪一步：最后一条过程要点；没在做是 ''。"""
    if not talk.busy(): return ''
    msgs = talk.load()['messages']; ai = next((x for x in reversed(msgs) if x.get('role') == 'ai'), None)
    if not ai: return '正在想…'
    st = [x for x in ai.get('steps') or [] if x.get('kind') == 'step']
    return re.sub(r' ×\d+$', '', st[-1]['text']) if st else ('正在回复' if ai.get('live') or ai.get('text') else '正在想…')


def secs(a, b=None):
    try:
        t0 = time.mktime(time.strptime(a, '%Y-%m-%d %H:%M:%S'))
        t1 = time.mktime(time.strptime(b, '%Y-%m-%d %H:%M:%S')) if b else time.time()
        return max(0, int(t1 - t0))
    except (TypeError, ValueError): return 0


# ---------- 每种子任务的固定流程（替用户说给子任务 AI 的第一句话；措辞避开只认页面的词，chat.gate 会拦） ----------
def ask(job, kind, want=''):
    from . import board, workbench
    pd = board.project_dir(job) or job.dir; prog = engine.PROGRAM; edit = engine.SCRIPT
    extra = f'\n用户这次的要求：{want}' if want.strip() else ''
    if kind in workbench.START_COLS: return workbench.ask_start(job, kind).replace(f'（审片台“开始做{kind}”按钮发的：这是新开的一段对话，前面的对话不在这里，要用的都从项目文件里读。）\n', '') + extra
    head = (f'做这个项目的「{TITLE.get(kind, kind)}」。项目文件夹 {pd}，审片台数据 {job.dir}。\n'
            f'先读项目材料：{pd}/项目.json、项目文案（{pd}/03_成片/ 下的 <项目名>.md，或文稿栏的稿子）、{pd}/02_制作/反馈记录.md（有的话）、'
            f'各栏现在的状态（python3 "{edit}" workbench "{job.dir}" --list）；再看固定规矩里“我的经验”那条和这个 IP 的配置档，照着做。\n')
    if kind == '导航条':
        st = workbench.navbar(job)['state']
        body = (workbench.ASK_NAV_RENDER if st == 'draft' and not want.strip() else
                '给这个项目加章节导航条（成片顶上按章节分段的那条进度条），从文字初稿一直做到放进成片：按固定规矩里“章节导航条的做法”①到④做'
                '（nav-draft 写章节 → validate、render 出条 → nav 放进成片 → 已有审核线的建新一版审核线把导航条带上）。做完告诉我去审片栏看。')
    elif kind == 'B-roll':
        body = (f'按 thinkcut-edit 技能第 2 步「配 B-roll」做（先读 {engine.SKILL}/SKILL.md 和它指到的配 B-roll 说明）：plan 出匹配稿，先演练再 apply 一次写进达芬奇；'
                '有拿不准、要我挑的镜头发到审片台等我看，不在对话里一条条问。做完告诉我配了几处、去哪看。')
    elif kind == '简介标签':
        body = (f'写这个项目的发布文案：标题、各平台标题、简介和标签（按这个 IP 配置的平台和口吻；规矩见 {prog}/projects/skills/thinkcut-upload/SKILL.md 里写文案那段，'
                f'各平台标题照 {prog}/projects/skills/thinkcut-upload/references/各平台标题.md 写进项目文案「## 各平台标题」；有成片字幕按成片说的话写，没有按项目文案）。'
                '项目文案里已经有的直接用，不重写；用户这次要求重写的除外。'
                f'写好按 {engine.SKILL}/references/审片工作台.md 里“上传文案”那一行做：先 project.py copy-apply 写进 项目.json，再发一张 改字 --draft 告诉我这是初稿，等我在发布栏看、改。'
                '只写文案，不存草稿、不上传。做完一句话告诉我写了什么标题。')
    elif kind == '各平台标题':
        # 2026-12-03 用户：每个平台的标题应该不一样，照 dbs-title-cover-intro 的意见自动生成
        body = (f'照 {prog}/projects/skills/thinkcut-upload/references/各平台标题.md 给这个项目出各平台标题：小红书／B 站标题 3 个、抖音／视频号文案 1～2 个、抖音主页封面两行，每条带一句理由；'
                f'方向按定稿的文案，不再出选题菜单。写进项目文案「## 各平台标题」一节（放在「## 口播正文」前面，已有这一节就整节换掉，文案其余部分一字不动），'
                f'写完用 python3 "{prog}/projects/bin/project.py" titles "{pd}" 核对每个平台读出来的标题。'
                '小红书／B 站／视频号共用的封面文字在「## 封面文字」，用户没要求不改。只写文案，不存草稿、不上传。做完一句话告诉我各组第一个是什么、去发布栏点选。')
    else:
        body = '按用户的要求做，做完说清做了什么、要我去哪看。'
    return head + body + extra


# ---------- 收时间线：大家一起用的一份 ----------
class TidyGroup:
    """包着 workbench.Tidy：总对话、“提交 AI”、各子任务每一轮开始调 before()、做完调 after()。
    第一个开始的记一份时间线，最后一个做完才真的收（中间做完的不收：别人可能正建着临时线）；达芬奇正被别人写着就在后台等写完再收，收的结果写进总对话。"""

    def __init__(self, tidy, say=lambda text: None, wait=1800, tick=3.0):
        self.tidy, self.say, self.wait, self.tick = tidy, say, wait, tick
        self.lock = threading.Lock(); self.n = 0; self.snap = None; self.logs = []; self.retry = None

    def before(self):
        with self.lock:
            self.n += 1
            if self.n == 1: self.snap = self._names()
            return self.snap

    def _names(self):
        try: return self.tidy.before()
        except Exception: return None

    def after(self, before=None, log=None):
        with self.lock:
            self.n = max(0, self.n - 1)
            if log: self.logs.append(log)
            if self.n: return ''                         # 还有别的在做：最后一个做完再收
            snap, logs, self.logs = self.snap, self.logs, []
        text, busy = self.tidy.run(snap, logs)
        if busy: self._later(snap, logs)
        return text

    def _later(self, snap, logs):
        """达芬奇被别人写着：后台等它写完再收（不和别的写入并发），收好写进总对话。"""
        if self.retry and self.retry.is_alive(): return
        def go():
            t0 = time.time()
            while time.time() - t0 < self.wait:
                time.sleep(self.tick)
                with self.lock:
                    if self.n: return                    # 又有活开始了：留给它做完时收
                text, busy = self.tidy.run(snap, logs)
                if not busy:
                    if text: self.say(text)
                    return
        self.retry = threading.Thread(target=go, daemon=True); self.retry.start()


# ---------- 一个子任务 ----------
class TaskSessions:
    """子任务自己的会话号：存在 任务.json（不和总对话、“提交 AI”共用）。"""

    def __init__(self, t): self.t = t

    def get(self, eid):
        m = self.t.meta()
        if m.get('engine_last') and m['engine_last'] != eid: return None
        return ((m.get('sessions') or {}).get(eid) or {}).get('id')

    def put(self, eid, sid):
        def f(m):
            if m.get('engine_last') and m['engine_last'] != eid: m['sessions'] = {}
            m.setdefault('sessions', {})[eid] = {'id': sid, 'at': now()}; m['engine_last'] = eid
        self.t.edit(f)

    def drop(self, eid): self.t.edit(lambda m: (m.get('sessions') or {}).pop(eid, None))


class Task:
    def __init__(self, mgr, d):
        self.mgr, self.dir, self.id = mgr, Path(d), Path(d).name
        self.lock = threading.RLock()
        job = mgr.job
        self.chat = chat.Chat('task', self.dir / chat.FILE, lambda: engine.workdir(job), lambda: engine.writable_dirs(job), self.dir / '代办', None,
                              job=job, alive=mgr.alive, attach=mgr.main.attach_dir(), task=self)
        self.chat.sessions = TaskSessions(self); self.chat.tidy = mgr.tidy; self.chat.on_end = self.ended

    # 记录
    def meta(self):
        try: d = json.loads((self.dir / '任务.json').read_text(encoding='utf-8'))
        except (OSError, ValueError): d = {}
        return d if isinstance(d, dict) else {}

    def edit(self, fn):
        with self.lock:
            m = self.meta(); out = fn(m); self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.dir / f'任务.json.{os.getpid()}.tmp'; tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8'); os.replace(tmp, self.dir / '任务.json')
            return out

    @property
    def title(self): return self.meta().get('title') or '子任务'

    def env(self):
        return {'THINKCUT_DV_WAIT_FILE': str(self.dir / WAIT_DV), 'THINKCUT_RENDER_WAIT_FILE': str(self.dir / WAIT_RENDER), 'THINKCUT_TASK': self.id}

    def waiting(self):
        """在排队等什么（达芬奇／渲染）：记号文件在、写它的进程还活着才算。"""
        for f, what in ((WAIT_DV, '达芬奇'), (WAIT_RENDER, '渲染')):
            p = self.dir / f
            try: pid = int(json.loads(p.read_text(encoding='utf-8')).get('进程') or 0)
            except (OSError, ValueError, AttributeError): continue
            if pid and _alive(pid): return what
            with contextlib.suppress(OSError): p.unlink()          # 进程不在了：记号是残留
        return ''

    def state(self):
        m = self.meta(); st = m.get('state') or '排队'
        if self.chat.busy():
            w = self.waiting(); return f'等{w}' if w else '在做'
        if st == '在做': return '已中断'                           # 服务重启过：上次没做完
        return st

    def step(self):
        """正在做哪一步（最后一条过程要点）。"""
        return live_step(self.chat)

    def card(self):
        m = self.meta(); st = self.state(); end = m.get('ended') if st not in ('在做', '等达芬奇', '等渲染') else None
        return {'id': self.id, 'kind': m.get('kind') or '其他', 'title': m.get('title') or '子任务', 'want': m.get('want') or '', 'by': m.get('by') or '页面',
                'state': st, 'step': self.step(), 'created': m.get('created') or '', 'started': m.get('started') or '', 'ended': m.get('ended') or '',
                'secs': secs(m['started'], end) if m.get('started') else 0, 'summary': m.get('summary') or '', 'error': m.get('error') or '', 'ok': m.get('ok') or '',
                'column': COLUMN.get(m.get('kind') or '', ''), 'busy': self.chat.busy(), 'for': m.get('for') or '', 'where': m.get('where') or [],
                **(self.trace() if COLUMN.get(m.get('kind') or '') in OWN_COL else {})}

    def trace(self):
        """封面、发布的子任务在自己栏里能点开看每一步（2026-12-03 用户：“应该在封面这个 UI 里就能自动看到这个状态，而不是必须靠对话和事项”）：
        这个子任务最后一轮 AI 的过程要点和最后说的话。"""
        try: ai = next((x for x in reversed(self.chat.load()['messages']) if x.get('role') == 'ai'), None)
        except Exception: ai = None
        if not ai: return {'steps': [], 'reply': ''}
        return {'steps': [{'at': x.get('at') or '', 'kind': x.get('kind') or 'step', 'text': x.get('text') or ''} for x in (ai.get('steps') or [])[-40:]],
                'reply': engine.first_line(ai.get('text') or '', 300) if ai.get('text') else ''}

    # 开始、结束
    def launch(self):
        m = self.meta(); text = ask(self.mgr.job, m.get('kind') or '其他', m.get('want') or '')
        text += (f'\n做完以后：改了成片哪几段，用 python3 {engine.SCRIPT} task where {self.id} --dir "{self.mgr.job.dir}" --where "0:11-0:40,4:19.96-4:32.74" 写上（秒或 分:秒；'
                 '用户在事项卡上点“▶ 达芬奇 m:ss”就跳到那一帧看，2026-12-03 用户：“这里应该能定位到达芬奇那一帧”）；回话里也写清在哪条线、几分几秒。')
        shown = f'{m.get("title")}（{"审片台按钮" if m.get("by") == "页面" else "总管 AI 开的"}）：按固定流程做' + (f'。要求：{m["want"]}' if m.get('want') else '') + '。'
        self.edit(lambda x: x.update(state='在做', started=x.get('started') or now(), ended=''))
        r = self.chat._start(shown, [], [], {'kind': 'text', 'send': text}, extra={'sent': text})
        if r.get('offline'): self.edit(lambda x: x.update(state='出错', error='AI 用不了：到设置里登录或换一个 AI', ended=now()))
        return r

    def ended(self, state):
        """子任务的一句做完了（第一句、或用户在子任务里后来说的）：更新卡片，结果告诉总对话。"""
        msgs = self.chat.load()['messages']; ai = next((x for x in reversed(msgs) if x.get('role') == 'ai'), None) or {}
        summary = engine.first_line(ai.get('text') or '', 300); err = ai.get('error') or ''
        if state == '完成': st = '等你看' if ai.get('options') or self.mgr.awaiting(self) else '做完'
        elif state == '已停止': st = '已停止'
        elif state == '被插话打断': return
        else: st = '出错'
        self.edit(lambda m: (m.update(state=st, ended=now(), summary=summary, error=err if st == '出错' else ''), m.pop('ok', None)))   # 又做完一句：之前点的“可以”作废，再等用户看
        self.mgr.report(self, st, summary, err)
        self.mgr.pump()


def _alive(pid):
    try: os.kill(int(pid), 0); return True
    except PermissionError: return True
    except (ProcessLookupError, ValueError, OverflowError): return False


# ---------- 一个项目的子任务管家 ----------
class Tasks:
    def __init__(self, job, main, tidy=None, alive=lambda: None, limit=None):
        self.job, self.main, self.tidy, self.alive = job, main, tidy, alive
        self._limit = limit
        self.lock = threading.RLock(); self.all = {}
        self.root = job.dir / '审片工作台' / DIR
        for d in sorted(self.root.glob('*')) if self.root.is_dir() else []:
            if d.is_dir() and NAME.fullmatch(d.name): self.all[d.name] = Task(self, d)
        for t in self.all.values():                     # 服务重启：排着队的接着排，做到一半的标“已中断”
            if t.meta().get('state') == '在做': t.edit(lambda m: m.update(state='已中断', ended=now()))
        if any(t.meta().get('state') == '排队' for t in self.all.values()): threading.Thread(target=self.pump, daemon=True).start()

    def limit(self): return self._limit or engine.task_limit()

    def list(self): return sorted(self.all.values(), key=lambda t: t.id)

    def get(self, tid):
        t = self.all.get(str(tid or ''))
        if not t: raise chat.Oops('没有这个子任务（可能被清掉了）：刷新看看')
        return t

    def running(self):
        me = threading.current_thread()              # 子任务刚做完、还在收尾的那条线程不算占着位置（ended → pump 时）
        return [t for t in self.all.values() if t.chat.busy() and t.chat.thread is not me]

    def busy(self): return bool(self.running())

    def cards(self): return [t.card() for t in self.list()]

    def start(self, kind, want='', by='页面', for_=''):
        """开一个子任务（排队或马上开），总对话里加一张卡片。返回 {task, state}。
        for_：为哪条意见开的（审片标记 #12、项 动3、文稿意见 稿2；2026-12-03 统一事项栏：页面上挂到那张事项卡下面）。"""
        kind = str(kind or '').strip(); want = str(want or '').strip()[:2000]; for_ = str(for_ or '').strip()[:40]
        if kind not in chat.TASK_KINDS: raise chat.Oops(f'子任务种类只能是：{"、".join(chat.TASK_KINDS)}')
        if kind == '其他' and not want: raise chat.Oops('“其他”子任务要写清做什么')
        g = chat.gate(want) if want else []
        if g: raise chat.Oops(g[0][1])                    # 导出、发布、定稿只认页面上点，子任务也不收
        st = engine.engine_status(engine.chosen())
        if not st['logged_in']: raise chat.Oops(st['why'] or f'{st["name"]} 现在用不了：到设置里登录或换一个 AI')
        with self.lock:
            same = [t for t in self.all.values() if t.meta().get('kind') == kind and kind != '其他' and t.state() in ('排队', '在做', '等达芬奇', '等渲染')]
            if same: raise chat.Oops(f'「{same[0].title}」已经在做了：点开它的卡片看进度，要补充就在里面说')
            tid = f'{time.strftime("%y%m%d-%H%M%S")}-{uuid.uuid4().hex[:6]}'; d = self.root / tid
            t = Task(self, d)
            title = TITLE.get(kind, kind) if kind != '其他' else engine.first_line(want, 16)
            t.edit(lambda m: m.update(kind=kind, title=title, want=want, by=by, state='排队', created=now(), **({'for': for_} if for_ else {})))
            self.all[tid] = t
            self.main.add(role='task', task=tid, text=f'开了子任务「{title}」' + (f'：{want}' if want else ''))
        self.pump()
        return {'task': tid, 'state': t.state(), 'title': title}

    def pump(self):
        """有空位就按先后开排队的。"""
        with self.lock:
            free = self.limit() - len(self.running())
            for t in self.list():
                if free <= 0: break
                if t.meta().get('state') == '排队' and not t.chat.busy():
                    with contextlib.suppress(Exception): t.launch()
                    free -= 1
            self.alive()

    def stop(self, tid):
        t = self.get(tid)
        if t.chat.busy(): return t.chat.stop()
        if t.meta().get('state') == '排队':
            t.edit(lambda m: m.update(state='已停止', ended=now())); self.report(t, '已停止', '', ''); return {'stopped': True}
        return {'stopped': False}

    def ack(self, tid, on=True):
        """用户在事项卡上点“✓ 可以”：子任务做完了、看过了，收进已解决（2026-12-03 用户：“这里怎没有我确认的选项了”）；on=False 撤回。只记 ok，状态不动。"""
        t = self.get(tid); st = t.meta().get('state')
        if on:
            if st not in ('等你看', '做完', '出错', '已中断', '已停止'): raise chat.Oops('这个子任务还没做完，做完再点')
            t.edit(lambda m: m.update(ok=now()))
        else:
            if not t.meta().get('ok'): raise chat.Oops('这个子任务没有点过“可以”')
            t.edit(lambda m: m.pop('ok', None))
        return {'ok': True}

    def stop_all(self):
        for t in self.running():
            with contextlib.suppress(Exception): t.chat.stop()

    def awaiting(self, t):
        """子任务做完后它那一栏有没有发出来、在等用户看的项（发到栏目里、还没撤回、开始以后发的）。"""
        col = COLUMN.get(t.meta().get('kind') or '')
        if not col: return False
        try:
            from . import board
            since = t.meta().get('started') or ''
            def when(x): return str(((x.get('versions') or [{}])[-1]).get('at') or x.get('created') or '')        # 最新一版什么时候发的
            return any(x.get('column') == col and when(x) >= since for x in board.live(board.load(self.job)['items']))
        except Exception: return False

    # 告诉总对话
    def report(self, t, st, summary, err):
        word = {'等你看': '做好了，等你看', '做完': '做完了', '出错': '出错了', '已停止': '停下了'}.get(st, st)
        text = f'子任务「{t.title}」{word}' + (f'：{summary}' if summary and st != '出错' else f'：{err}' if err else '。')
        act = [{'label': '打开子任务', 'task': t.id}]
        col = COLUMN.get(t.meta().get('kind') or '')
        if st == '等你看' and col: act.append({'label': '去那一栏', 'col': col})
        try: pics = self.main.find_pics(summary) if summary and st != '出错' else []       # 子任务结果里提到的图，总对话里也直接显示
        except Exception: pics = []
        self.main.add(role='note', text=text, task_done=t.id, actions=act, **({'pics': pics} if pics else {}))
        self.main.edit(lambda d: d.setdefault('task_news', []).append({'id': t.id, 'title': t.title, 'state': st, 'summary': summary or err, 'at': now()}))

    def news_for_prompt(self):
        """总管 AI 下一句话里补上的：子任务结果（说过一次就清掉）和还在做的。"""
        news = self.main.edit(lambda d: d.pop('task_news', None)) or []
        lines = [f'（ThinkCut：子任务「{x["title"]}」{x["state"]}：{engine.first_line(x["summary"], 200) or "没留话"}）' for x in news[-8:]]
        doing = [f'{t.title}（{t.state()}）' for t in self.list() if t.state() in ('排队', '在做', '等达芬奇', '等渲染')]
        if doing: lines.append('（ThinkCut：还在做的子任务：' + '、'.join(doing) + '）')
        return lines

    # 总管 AI 用命令行开的：请求单
    def take_requests(self):
        """审片台服务每隔一会儿看一眼 请求/：一张单子开一个子任务，结果写回 <单子>.结果.json（命令行等它）。"""
        d = self.root / REQ
        for f in sorted(d.glob('*.json')) if d.is_dir() else []:
            if f.name.endswith('.结果.json'): continue
            try: q = json.loads(f.read_text(encoding='utf-8'))
            except (OSError, ValueError): q = None
            try:
                if not isinstance(q, dict): raise chat.Oops('请求单坏了')
                out = {'ok': True, **self.start(q.get('kind'), q.get('want') or '', by='总管 AI', for_=q.get('for') or '')}
            except chat.Oops as e: out = {'ok': False, 'error': str(e)}
            res = f.with_name(f.stem + '.结果.json'); res.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
            with contextlib.suppress(OSError): f.unlink()

    # 以前的对话里列做完的子任务
    def archives(self):
        out = []
        for t in self.list():
            c = t.card()
            if c['busy'] or c['state'] == '排队': continue
            out.append({'id': 'task-' + t.id, 'title': f'子任务：{c["title"]}（{c["state"]}）', 'started': c['started'] or c['created'], 'ended': c['ended'], 'n': len(t.chat.load()['messages'])})
        return out

    def archive_get(self, aid):
        t = self.get(str(aid)[5:]); c = t.card(); d = t.chat.load()
        return {'ok': True, 'id': aid, 'title': f'子任务：{c["title"]}', 'started': c['started'] or c['created'], 'ended': c['ended'], 'messages': d['messages'], 'queue': d.get('queue') or []}


# ---------- 命令行（总管 AI 用）：thinkcut_edit.py task start|list ----------
def job_dir(d):
    """命令行给的文件夹 → 审片台数据文件夹：本身有 审片工作台/ 就是它；项目文件夹就找 02_制作/自动剪辑。"""
    p = Path(d).expanduser().resolve()
    for x in (p, p / '02_制作' / '自动剪辑'):
        if (x / '审片工作台').is_dir() or (x / 'job.json').is_file(): return x
    raise SystemExit(f'{p} 不是项目（找不到 审片工作台/）：--dir 写项目的审片台数据文件夹')


def cli(jobdir, a):
    root = Path(jobdir) / '审片工作台' / DIR
    if a.action == 'where':        # 子任务写上改了成片哪几段（2026-12-03：事项卡上一点达芬奇就跳过去）
        from .workbench import parse_where
        if not a.kind or not NAME.fullmatch(a.kind): raise SystemExit('where 后面写子任务编号（如 261203-140210-a1b2c3，task list 能看到）')
        if not getattr(a, 'where', None): raise SystemExit('要写 --where "0:11-0:40,4:19.96-4:32.74"')
        w = parse_where(a.where); f = root / a.kind / '任务.json'
        if not f.is_file(): raise SystemExit(f'没有这个子任务：{a.kind}')
        m = json.loads(f.read_text(encoding='utf-8')); m['where'] = w; tmp = f.with_suffix('.part')
        tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8'); os.replace(tmp, f)
        print(f'子任务 {a.kind} 记上了 {len(w)} 段：用户在事项卡上点一下达芬奇就跳过去'); return 0
    if a.action == 'list':
        rows = []
        for d in sorted(root.glob('*')) if root.is_dir() else []:
            if not (d.is_dir() and NAME.fullmatch(d.name)): continue
            try: m = json.loads((d / '任务.json').read_text(encoding='utf-8'))
            except (OSError, ValueError): continue
            rows.append(f'{d.name}  {m.get("title")}  {m.get("state")}  ' + engine.first_line(m.get('summary') or m.get('error') or m.get('want') or '', 80))
        print('\n'.join(rows) or '还没有子任务'); return 0
    if not a.kind: raise SystemExit('要写种类：' + '、'.join(chat.TASK_KINDS))
    if a.kind not in chat.TASK_KINDS: raise SystemExit('子任务种类只能是：' + '、'.join(chat.TASK_KINDS))
    q = root / REQ; q.mkdir(parents=True, exist_ok=True)
    f = q / f'{time.strftime("%y%m%d-%H%M%S")}-{uuid.uuid4().hex[:6]}.json'
    tmp = f.with_suffix('.part'); tmp.write_text(json.dumps({'kind': a.kind, 'want': a.want or '', 'at': now(), **({'for': a.for_} if getattr(a, 'for_', None) else {})}, ensure_ascii=False), encoding='utf-8'); os.replace(tmp, f)
    res = f.with_name(f.stem + '.结果.json'); t0 = time.time()
    while time.time() - t0 < a.wait:
        if res.is_file():
            r = json.loads(res.read_text(encoding='utf-8')); res.unlink(missing_ok=True)
            if not r.get('ok'): raise SystemExit('子任务没开：' + r.get('error', ''))
            print(f'开了子任务「{r.get("title")}」（{r.get("state")}，编号 {r.get("task")}）：用户在对话里的卡片上看进度；做完结果会告诉你。'); return 0
        time.sleep(0.3)
    print('请求单交了，但审片台服务没在跑或没接（审片台开着时会自动开这个子任务）。请用户打开这个项目的审片台。'); return 1
