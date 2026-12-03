# -*- coding: utf-8 -*-
"""AI 对话框（2026-11-27 用户要）：程序里随时跟 AI 说一句。

用户原话：“加一个我跟AI的对话框，但平时对话框可以隐藏起来，我可以随时在程序里跟AI说一句话。比如说，我现在这个最新的项目我要开项，
或者我已经开完项了，但是我想往里添加资料，比如说我的B roll、A roll什么的，我直接跟AI说，它就直接能帮我整理好……
也有一些可能其他的事儿想调用AI能力，比如说我让它把这个东西存档一下，存到我们这规范路径里。”

- 两种范围：
  · 项目（审片台里）：对话属于这个项目，接着这个项目“提交 AI”的同一条会话（审片工作台/AI引擎.json 的 sessions），AI 记得前面做过什么。
    记录在 <项目>/审片工作台/对话.json。工作目录、权限和“提交 AI”一样；导出、上传在程序入口拦（THINKCUT_AI_SCOPE=chat，thinkcut_broker.enforce）。
  · 首页：不属于某个项目，开项、在项目之间查、存档、整理。记录和会话在程序数据文件夹（ThinkCut/首页对话/对话.json）。
    工作目录是自己的工作区；程序入口只让跑 project.py（开项、存档，上传除外）、挪进回收站、IP 配置、素材库（THINKCUT_AI_SCOPE=home，thinkcut_broker.home_policy）。
  · 首页专管首页，项目专管这个项目，不混（2026-11-27 用户补充：“不能把所有项目混在一个对话里，容易影响上下文”）：
    首页的 AI 开项或认准某个项目后，回复最后一行写“转到项目：<项目文件夹>”，程序核对是真项目（片子文件夹里、有 项目.json）后，
    把用户这句话带进那个项目自己的对话（一条“从首页转过来”，点“接着做这件事”才发给项目的 AI），首页给“进入项目”按钮；首页对话不因此能写那个项目。
- 用哪个 AI、哪个模型：就是右上角／设置里选的（engine.chosen、model_of），每句话现读；用户不换，对话就不换（2026-11-27 用户定）。
- 后台引擎、权限（2026-11-30 起和本地一样，不再有沙盒和代办）都和“提交 AI”一样（engine.py）；Claude 加 --include-partial-messages，回复一个字一个字出来。
- 整片导出、上传发布、定稿只认用户在页面上亲手点：对话里说“导出吧”“发布吧”“定稿”程序直接回一句并给“去那一栏”的按钮，不交给 AI；
  万一 AI 自己去跑，程序入口也不跑（thinkcut_broker.enforce → chat_policy），导出、上传的闸也照旧在程序里。删东西只能挪进回收站（bin/thinkcut_trash.py）。
- AI 要用户选：回复最后一行写“选项：A …｜B …”，页面上变成按钮，点了就当用户回了那句。
- 拖文件进来：项目里直接放进 01_原始素材（materials.receive：同名不覆盖、大文件边收边写、半截不留，和文稿栏“素材”同一套、同一份 备料.json），
  再把放在哪告诉 AI；首页对话不收文件（放素材是项目里的事）。用户说了文件在哪：AI 用 workbench <项目> --add-material 路径（同一套规矩）。
- 2026-11-30 用户：“对话栏里它不能添加截图，不能排队命令……还有插话，这都得加进去。”“插话指的就是那个可以把消息立刻发送给他。”
  · 贴图（截图、图片）：⌘V、拖进来、点按钮都行。存进这段对话旁边的 对话附件/（项目：<审片台数据>/审片工作台/对话附件；首页：首页对话/对话附件），
    文件名程序起（日期-时间-随机），只收 PNG/JPEG/GIF/WebP（看文件头，不看扩展名）、一张不超过 20 MB、一句最多 8 张；页面取缩略图也只认这个文件夹里程序起的名字。
    发给 AI：Claude 在话里写完整路径让它用 Read 看；Codex 另加 --image。不发到任何外部服务（AI 自己的会员服务除外，和平时一样）。
  · 排队：AI 在回复（或在处理“提交 AI”）时，点“排队”这句话进队列（记在对话.json 的 queue，页面上能删）；这一句正常做完自动发下一条。
    点了“停止”或出错时不自动发，留着让用户点“发下一条”或删掉。
  · 插话：AI 在回复时，点“插话”现在就把这句送进去。Claude Code 真插进正在跑的这一轮（--input-format stream-json，它跑完手上这个工具就看到）；
    Codex 没法往正在跑的一轮里送话：停下这一轮、接着同一条会话把这句话发给它（做过的事它都记得），页面上写明是“停下重跑”。
  · 停止不卡（2026-11-30 用户：“停止它现在这个对话就卡死在这儿了”）：连 AI 起的命令一起结束（engine.kill），最多等几秒就把这一句标成“已停止”。
- 以前的对话（0.3.1 栏目“开始做…”存的老对话，只读）：页面顶部钟表“以前的对话”列出来、点开看（archives / archive_get，只认程序起的名字）；做完的子任务也列在这里（workbench 合进来）。
  0.3.1 那种“存档总对话、换新对话”的做法 0.3.2 撤了（2026-12-01 用户：“应该是并行，然后有一个总的会话来管理其他的子会话……封面本身可以独立于这些上下文来开始干，没必要占着整个上下文”）。
- 子任务（2026-12-01，thinkcut/task.py）：长活各开一个子任务，每个是一段 kind='task' 的 Chat（自己的记录、会话号，不带总对话历史），同时跑；
  项目的总对话里每个子任务一张卡片（role='task' 的记录 + state() 里的 tasks），做完总对话里出一句结果，并在总管 AI 下一句话里补上（task_news）。
- AI 回复里提到的图片直接显示（2026-12-01 用户：“abc样式我看不到啊”“我觉得这个应该解决一下，在对话框里”）：一句回复做完，程序从回复里认出
  图片路径（完整路径、相对项目文件夹的路径、或装着图片的文件夹；PNG/JPEG/WebP/GIF），记在这条回复的 pics 里（最多 PICS_MAX 张），页面在回复下面出缩略图和文件名，点开看大图。
  页面取图走 /api/chat/pic（pic_bytes）：只给这段对话能看的文件夹（项目对话、子任务：这个项目文件夹；首页：放项目的文件夹和首页工作区；再加对话附件）里的图片，
  路径里有 ..、指到外面的软链接、不是图片的都不给。AI 的提示里写了这条（规矩 11）。
- 排队的“现在发”（send_now）：从队列拿出来当插话立刻送（Claude 真插进当前一轮；Codex 停下这一步带着这句接着做）；AI 没在忙就直接发。
"""
import hashlib
import contextlib
import json
import os
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

from . import engine, slash

FILE = '对话.json'
ARCH = '对话存档'               # 新开一段时，旧的整段存这里（只读，页面能翻）
ARCH_NAME = re.compile(r'^\d{6}-\d{6}-[0-9a-f]{6}$')
ATTACH = '对话附件'              # 贴的图片放这段对话旁边的这个文件夹
IMG_MAX = 20 * 1024 * 1024       # 一张图最大 20 MB
IMG_EACH = 8                     # 一句最多带几张
IMG_NAME = re.compile(r'^\d{6}-\d{6}-[0-9a-f]{6}\.(?:png|jpg|gif|webp)$')
QUEUE_MAX = 20
PICS_MAX = 12                    # AI 一句回复下面最多显示几张图
PIC_EXT = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif'}
PIC_BIG = 40 * 1024 * 1024       # 太大的不给页面（不是样张）
PIC_TICK = re.compile(r'`([^`\n]{1,400})`')
PIC_ABS = re.compile(r'(?:^|(?<=[\s(（「“"\'：:]))(/[^\n`]{1,400})', re.M)       # 完整路径：从 / 起到行尾，下面再从长到短试哪一段真有
PIC_REL = re.compile(r'[^\s`\'"“”「」<>()（）|｜，。、；：！？*]+\.(?:png|jpe?g|webp|gif)\b', re.I)
KEEP = 300                       # 记录最多留多少条
STEPS = 30                       # 每条回复的过程要点最多留几条
OPT = re.compile(r'^\s*(?:选项|请选)[:：]\s*(.+?)\s*$')
TASK_KINDS = ('封面', '动画', '导航条', 'B-roll', '简介标签', '各平台标题', '其他')      # 子任务种类（task.py 的固定流程按它）
FOCUS = re.compile(r'^\s*(?:转到|接到)项目[:：]\s*(.+?)\s*$')

# 只认页面上亲手点的三件事：对话里说了，程序直接回一句（不交给 AI）。问问题（吗、怎么、哪……）照常交给 AI 回答。
GATES = [
    ('export', re.compile(r'导出(?:整片|成片|视频|片子|4\s*K|吧|一下|出来|了吧)|(?:出|导)成片|渲染成片|^\s*导出\s*$'),
     '导出整片要你在页面上亲手点：到审片栏看完，点“这一栏定了”，AI 才会导出。对话里说“导出”不算。', '审核线', '去审片栏'),
    ('publish', re.compile(r'发布(?!栏|文案|标题|简介|标签|说明|时间|记录|设置|页|前|之前|以前|后|之后|以后|过|的(?:标题|简介|标签|文案|文字|时间))|发到(?:各|平台|抖音|[Bb]站|小红书|视频号|快手|油管|YouTube)|上传到?(?:蚁小二|平台|各平台|抖音|[Bb]站|小红书|视频号)|存(?:到|进)?(?:蚁小二)?草稿'),
     '上传、发布要你在页面上亲手点：到发布栏看好标题简介，点“存到蚁小二草稿”；正式发布在蚁小二客户端里点。对话里说了不算。', '上传文案', '去发布栏'),
    ('settle', re.compile(r'定稿(?!后|之后|以后|前|之前|以前|过|了?的|时)|这一栏定了|替我(?:确认|点)|帮我(?:确认|点(?:可以|定))'),
     '定稿、确认要你在页面上亲手点（每一栏的“定稿”“这一栏定了”“可以”）。对话里说了不算，AI 也不能替你点。', '', '我知道了'),
]
# 2026-11-29 QA走查：“把发布文案做完”“把定稿后的标题改一下”是让 AI 干活，不是让它替你发布、定稿——“发布”“定稿”后面跟着 文案、栏、标题、之后 这些的不拦
ASK = re.compile(r'[?？吗呢么]|怎么|如何|哪|什么|能不能|可不可以|是不是|多少|为啥|为什么|没有')


def now(): return time.strftime('%Y-%m-%d %H:%M:%S')


def gate(text):
    """用户的话是不是在要求导出、发布、定稿（不是问问题）：返回说到的每一件 [(种类, 回话, 栏目, 按钮字)]，没有就是空的。"""
    t = str(text or '')
    if ASK.search(t): return []
    return [(kind, say, col, label) for kind, rx, say, col, label in GATES if rx.search(t)]


def parse_tail(text):
    """从 AI 最后说的话里取出“选项：…”“接到项目：…”两行（页面上不显示原文）。返回 (正文, 选项, 项目路径)。"""
    lines = str(text or '').rstrip().split('\n'); opts, focus = [], ''
    keep = []
    for ln in lines:
        m = OPT.match(ln.replace('*', ''))
        if m:
            opts = [x.strip() for x in re.split(r'[｜|]', m[1]) if x.strip()][:6]; continue
        m = FOCUS.match(ln.replace('*', '').replace('`', ''))
        if m: focus = m[1].strip().strip('"“”「」'); continue
        keep.append(ln)
    return '\n'.join(keep).strip(), opts, focus


class Oops(Exception):
    pass


def sniff(head):
    """看文件头认图片种类（不信扩展名）：png / jpg / gif / webp，别的返回空。"""
    if head.startswith(b'\x89PNG\r\n\x1a\n'): return 'png'
    if head.startswith(b'\xff\xd8\xff'): return 'jpg'
    if head[:6] in (b'GIF87a', b'GIF89a'): return 'gif'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP': return 'webp'
    return ''


class Chat:
    """一段对话（一个项目一个；首页一个）。页面每半秒来拿一次 state()，说话 send()、停 stop()、清空 clear()。"""

    def __init__(self, kind, file, workdir, writable, broker, sessions, *, job=None, roots=lambda: [], runner=None, alive=lambda: None, open_job=None, current=lambda: (None, None), attach=None, task=None):
        self.kind, self.file, self.job, self.roots, self.runner, self.alive, self.open_job, self.current = kind, Path(file), job, roots, runner, alive, open_job, current
        self._attach, self.task = (Path(attach) if attach else None), task      # 子任务：贴的图和总对话放一处（attach）；task＝它的 Task（提示里要用）
        self.tasks = None; self.on_end = None    # tasks：项目总对话的子任务管家（task.Tasks）；on_end(state)：每一句做完调一次（子任务用它更新卡片）
        self._workdir, self._writable, self.broker, self.sessions = workdir, writable, Path(broker), sessions
        self.lock = threading.RLock(); self.thread = None; self.proc = None; self.stopping = False
        self.live = None; self.restart = None; self.cur = None; self.waiter = None; self.cur_mid = None
        self.tidy = None; self.last_log = None        # tidy：项目对话每轮做完收一次时间线（workbench.Tidy，审片台服务给）

    # ---------- 记录 ----------
    def load(self):
        try: d = json.loads(self.file.read_text(encoding='utf-8'))
        except (OSError, ValueError): d = {}
        if not isinstance(d, dict): d = {}
        d.setdefault('messages', []); return d

    def save(self, d):
        self.file.parent.mkdir(parents=True, exist_ok=True); d['messages'] = d['messages'][-KEEP:]
        tmp = self.file.with_name(self.file.name + f'.{os.getpid()}.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8'); os.replace(tmp, self.file)

    def edit(self, fn):
        with self.lock:
            d = self.load(); out = fn(d); self.save(d); return out

    def add(self, before=None, **m):
        """加一条记录。before：插在这条前面（插话放在它插进去的那条回复前面，读起来顺）。"""
        m = {'id': uuid.uuid4().hex[:10], 'at': now(), **m}
        def f(d):
            i = next((k for k, x in enumerate(d['messages']) if before and x['id'] == before), None)
            d['messages'].append(m) if i is None else d['messages'].insert(i, m)
        self.edit(f); return m

    def update(self, mid, fn):
        def f(d):
            for m in d['messages']:
                if m['id'] == mid: fn(m); return m
        return self.edit(f)

    # ---------- 状态 ----------
    def busy(self): return bool(self.thread and self.thread.is_alive())

    def focus(self):
        """首页对话刚转过去的项目（只用来在标题下面显示、给“进入项目”按钮；首页对话不因此能写它。不在了就当没有）。"""
        if self.kind != 'home': return None
        f = self.load().get('focus')
        p = Path(f) if f else None
        return p if p and (p / '项目.json').is_file() else None

    def workdir(self): return Path(self._workdir())

    def writable(self): return list(self._writable())

    def state(self):
        d = self.load(); eid = engine.chosen(); st = engine.engine_status(eid)
        f = self.focus(); other = bool(self.runner and self.runner.busy())
        pd = self.material_project() if self.kind == 'project' else None
        busy = self.busy(); cur = engine.ENGINES.get((self.cur if busy else None) or eid)      # 正在跑的那个 AI；空着时看现在选的
        extra = {'tasks': self.tasks.cards()} if self.tasks else {}
        if self.task: extra['task'] = self.task.card()
        return {**extra, 'ok': True, 'kind': self.kind, 'busy': busy, 'other': other, 'messages': d['messages'][-120:], 'project': Path(pd).name if pd else '',
                'title': d.get('title') or '', 'narch': self.narch(),
                'queue': d.get('queue') or [], 'held': bool(d.get('queue')) and not busy and not other,
                'inter': 'live' if cur and cur.live_input else 'restart',
                'commands': slash.commands(eid),
                'focus': {'path': str(f), 'name': f.name} if f else None,
                'engine': {'id': eid, 'name': st['name'], 'state': '处理中' if self.busy() or other else st['state'], 'why': st['why'], 'online': st['logged_in']}}

    # ---------- 说话 ----------
    def check_files(self, files):
        """页面先传好的文件（拖进来的）：只认这段对话能放文件的项目里的 01_原始素材。"""
        out = []; base = self.material_project()
        for x in files or []:
            if not isinstance(x, dict): continue
            p = Path(str(x.get('path') or ''))
            full = (base / p).resolve() if base and not p.is_absolute() else p.resolve()
            if not base or (base / '01_原始素材').resolve() not in full.parents or not full.exists(): continue
            out.append({'name': str(x.get('name') or full.name), 'path': str(full.relative_to(base.resolve())), 'size': int(x.get('size') or 0)})
        return out

    # ---------- 贴的图片 ----------
    def attach_dir(self): return self._attach or self.file.parent / ATTACH

    def save_image(self, name, stream, n):
        """页面传来的一张图（请求体就是图片）：认文件头、限大小，存成程序起的名字。返回 {file, name, size}。"""
        if n is None or n <= 0: raise Oops('没收到图片')
        if n > IMG_MAX: raise Oops(f'图片太大了（{n / 1024 / 1024:.1f} MB，最多 20 MB）：截小一点再贴')
        data = stream.read(n)
        if len(data) != n: raise Oops('图片没传完整：再贴一次')
        ext = sniff(data[:16])
        if not ext: raise Oops('只能贴图片（PNG、JPEG、GIF、WebP）；别的文件请拖进来当素材')
        d = self.attach_dir(); d.mkdir(parents=True, exist_ok=True)
        fn = f'{time.strftime("%y%m%d-%H%M%S")}-{uuid.uuid4().hex[:6]}.{ext}'
        tmp = d / (fn + '.part'); tmp.write_bytes(data); os.replace(tmp, d / fn)
        return {'file': fn, 'name': Path(str(name or '')).name[:120] or f'图片.{ext}', 'size': n}

    def image_path(self, fn):
        """页面要看的图：只认 对话附件 里程序起的名字（不收路径、不收 ..），没有就 None。"""
        fn = str(fn or '')
        if not IMG_NAME.fullmatch(fn): return None
        d = self.attach_dir().resolve(); p = (d / fn).resolve()
        return p if p.parent == d and p.is_file() else None

    def check_images(self, images):
        out = []
        for x in images or []:
            if not isinstance(x, dict): continue
            p = self.image_path(x.get('file'))
            if not p: raise Oops('有张图片找不到了：去掉重新贴')
            out.append({'file': p.name, 'name': Path(str(x.get('name') or p.name)).name[:120], 'size': p.stat().st_size})
        if len(out) > IMG_EACH: raise Oops(f'一句最多带 {IMG_EACH} 张图')
        return out

    def image_bytes(self, fn):
        """页面取缩略图：(内容, 类型) 或 None。"""
        p = self.image_path(fn)
        if not p: return None
        return p.read_bytes(), {'png': 'image/png', 'jpg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp'}[p.suffix[1:]]

    def image_paths(self, images): return [str(self.attach_dir().resolve() / x['file']) for x in images or []]

    # ---------- AI 回复里提到的图片（2026-12-01） ----------
    def pic_roots(self):
        """页面能看哪些文件夹里的图：项目／子任务是这个项目文件夹，首页是放项目的文件夹和首页工作区；都加上对话附件。"""
        out = [self.attach_dir()]
        if self.kind in ('project', 'task'):
            pd = self.material_project()
            out.append(Path(pd) if pd else self.job.dir)
        else:
            out += [Path(r) for r in self.roots()] + [self.workdir()]
        res = []
        for r in out:
            with contextlib.suppress(OSError): res.append(Path(r).resolve())
        return res

    def pic_base(self):
        """相对路径从哪算：项目文件夹（首页是工作区）。"""
        if self.kind in ('project', 'task'):
            pd = self.material_project(); return Path(pd) if pd else self.job.dir
        return self.workdir()

    def pic_ok(self, raw):
        """一个路径能不能给页面看：图片、在能看的文件夹里（解开软链接以后也在）、不带 ..。能就返回解开后的路径。"""
        raw = str(raw or '')
        if not raw.startswith('/') or '\x00' in raw or '..' in Path(raw).parts: return None
        try: p = Path(raw).resolve(strict=True)
        except (OSError, RuntimeError): return None
        if p.suffix.lower() not in PIC_EXT or not p.is_file(): return None
        return p if any(r == p.parent or r in p.parents for r in self.pic_roots()) else None

    def _pic_target(self, cand):
        """一段文字是不是图片或装着图片的文件夹：返回 [路径…]（文件夹按名字排）；都不是就空。"""
        cand = cand.strip().rstrip('/') or '/'
        if '..' in Path(cand).parts: return []
        p = Path(os.path.expanduser(cand)) if cand.startswith(('/', '~')) else self.pic_base() / cand
        try:
            if p.is_dir(): return sorted((x for x in p.iterdir() if x.suffix.lower() in PIC_EXT and not x.name.startswith('.')), key=lambda x: x.name)[:PICS_MAX]
            if p.is_file() and p.suffix.lower() in PIC_EXT: return [p]
        except OSError: pass
        return []

    def find_pics(self, text):
        """AI 的回复里提到的图片：[{p 完整路径, name 文件名}]，按出现顺序、去重，最多 PICS_MAX 张；能看的文件夹外面的不要。"""
        text = str(text or ''); hits = []          # (位置, [路径…])
        for m in PIC_TICK.finditer(text):
            hits.append((m.start(), self._pic_target(m[1])))
        for m in PIC_ABS.finditer(text):           # 路径里可能有空格、中文逗号：从长到短试，取最长的真有的那一段
            seg = m[1]; cut = [i for i in range(len(seg), 1, -1) if i == len(seg) or seg[i] in ' \t，。、；：！？）)」”"\'*,;']
            for i in cut:
                got = self._pic_target(seg[:i].rstrip('.,，。'))
                if got: hits.append((m.start(), got)); break
        for m in PIC_REL.finditer(text):
            if not m[0].startswith('/'): hits.append((m.start(), self._pic_target(m[0])))
        out, seen = [], set()
        for _, ps in sorted(hits, key=lambda x: x[0]):
            for p in ps:
                q = self.pic_ok(str(p.absolute()))
                if not q or q in seen: continue
                seen.add(q); out.append({'p': str(p.absolute()), 'name': p.name})
                if len(out) >= PICS_MAX: return out
        return out

    def pic_bytes(self, raw):
        """页面取 AI 回复里的图：(内容, 类型) 或 None（不在能看的文件夹里、不是图片、太大都给 None）。"""
        p = self.pic_ok(raw)
        if not p or p.stat().st_size > PIC_BIG: return None
        return p.read_bytes(), PIC_EXT[p.suffix.lower()]

    def material_project(self):
        """拖进来的文件放哪个项目：只有项目对话能放（放进这个项目）；首页对话不管某个项目里的事。"""
        if self.kind in ('project', 'task'):
            from . import board
            return board.project_dir(self.job)
        return None

    def material_job(self):
        if self.kind in ('project', 'task'): return self.job
        raise Oops('首页的对话只管首页（开项、找项目、存档这些）：放素材请进那个项目，在项目里的对话框拖进来')

    def send(self, text, files=None, images=None, mode='send'):
        """mode：send 普通发；queue 排队（AI 在忙就进队列，不忙就直接发）；inter 插话（AI 在回复就现在送进去，不忙就直接发）。"""
        text = str(text or '').strip(); files = self.check_files(files); images = self.check_images(images)
        if not text and not files and not images: raise Oops('先写一句话')
        if len(text) > 8000: raise Oops('一次说的太长了（超过 8000 字）：分几次说，或者把长文放进文件里告诉 AI 在哪')
        c = slash.classify(text, engine.chosen()) if text else {'kind': 'text'}
        if c['kind'] == 'app': return self.app_command(c, text)          # /stop、/clear 这些 ThinkCut 自己做（AI 正在回复时也能用）
        with self.lock:
            other = bool(self.runner and self.runner.busy())
            if mode == 'queue' and (self.busy() or other): return self.enqueue(text, files, images)
            if mode == 'inter' and self.busy(): return self.interject(text, images, c)
            if mode == 'inter' and other: return self.enqueue(text, files, images, first=True)
            if self.busy(): raise Oops('AI 还在回上一句：点“排队”等它做完再发，点“插话”现在就送进去，或者先点“停止”')
            if other: raise Oops('AI 正在处理你在栏目里提交的意见（同一条会话）：点“排队”等它做完再发，或先在右下角点“停止”')
            return self._start(text, files, images, c)

    def _start(self, text, files, images, c, extra=None):
        with self.lock:
            me = self.add(role='me', text=text, **({'files': files} if files else {}), **({'images': images} if images else {}), **(extra or {}))
            if c['kind'] == 'deny':
                self.add(role='note', text=c['say'], slash=True, actions=[{'label': '看能用的命令', 'send': '/help'}]); return {'denied': True, 'id': me['id']}
            g = gate(text) if text else []
            if g:
                act = [{'label': label, 'col': col} for _, _, col, label in g if col]
                self.add(role='note', text='\n\n'.join(x[1] for x in g), gate=g[0][0], actions=act); return {'gate': g[0][0], 'id': me['id']}
            eid = engine.chosen(); st = engine.engine_status(eid)
            if not st['logged_in']:
                self.add(role='err', text=st['why'] or f'{st["name"]} 现在用不了', actions=[{'label': '打开设置', 'go': 'settings'}], retry=me['id'])
                return {'id': me['id'], 'offline': True}
            self.stopping = False
            if c.get('note'): self.add(role='note', text=c['note'], slash=True)
            ai = self.add(role='ai', text='', live='', steps=[], state='回复中', engine=eid, name=st['name'], ask=me['id'])
            self.cur = eid; self.restart = None
            self.thread = threading.Thread(target=self._run, args=(ai['id'], c.get('send') or text, files, eid, images), daemon=True); self.thread.start()
        return {'id': me['id'], 'reply': ai['id']}

    # ---------- 排队 ----------
    def enqueue(self, text, files, images, first=False):
        def f(d):
            q = d.setdefault('queue', [])
            if len(q) >= QUEUE_MAX: raise Oops(f'排队的已经有 {QUEUE_MAX} 条了：先删掉几条，或等前面的做完')
            item = {'id': uuid.uuid4().hex[:10], 'at': now(), 'text': text, **({'files': files} if files else {}), **({'images': images} if images else {})}
            q.insert(0, item) if first else q.append(item); return item
        item = self.edit(f)
        if self.runner and self.runner.busy() and not self.busy(): self._wait_then_next(lambda: self.runner.busy())
        return {'queued': item['id']}

    def unqueue(self, qid):
        """删掉排队的一条：不真删，挪进 unqueued（留 20 条），几秒内能撤销（requeue，2026-12-03）。"""
        def f(d):
            q = d.get('queue') or []; x = next((x for x in q if x.get('id') == qid), None)
            if not x: return 0
            k = q.index(x); q.remove(x); d['queue'] = q
            d['unqueued'] = ((d.get('unqueued') or []) + [{**x, 'pos': k, 'after': q[k - 1]['id'] if k else None, 'gone': now()}])[-20:]; return 1
        return {'removed': self.edit(f)}

    def requeue(self, qid):
        """撤销刚才删掉的排队：放回原来那条的后面（按前一条的编号找；前面那条已经发走了、或本来就在最前面，就放最前面）。"""
        def f(d):
            u = d.get('unqueued') or []; x = next((x for x in reversed(u) if x.get('id') == qid), None)
            if not x: raise Oops('找不到刚删掉的这条（可能已经撤销过了）')
            q = d.setdefault('queue', [])
            if len(q) >= QUEUE_MAX: raise Oops(f'排队的已经有 {QUEUE_MAX} 条了：先删掉几条再撤销')
            was_empty = not q
            k = next((i + 1 for i, y in enumerate(q) if x.get('after') and y.get('id') == x['after']), 0)
            u.remove(x); item = {k2: v for k2, v in x.items() if k2 not in ('pos', 'after', 'gone')}; q.insert(k, item); return item, was_empty
        item, was_empty = self.edit(f)
        if self.runner and self.runner.busy() and not self.busy(): self._wait_then_next(lambda: self.runner.busy())
        elif was_empty and not self.busy() and not (self.runner and self.runner.busy()):     # 删掉的时候 AI 正好做完（队列空了没接着发）：放回来就发
            with contextlib.suppress(Oops): self.next()        # 队列里本来还有别的、AI 闲着＝你停下过（“发下一条”等你点），不自动发
        return {'queued': item['id']}

    def send_now(self, qid):
        """排队条上的“现在发”（2026-12-01）：从队列里拿出这一条，AI 正在回复就当插话现在送进去；没在回复就直接发。"""
        with self.lock:
            other = bool(self.runner and self.runner.busy())
            if other and not self.busy(): raise Oops('AI 正在处理你在栏目里提交的意见（同一条会话），没法插进去：它做完会按顺序自动发')
            def f(d):
                q = d.get('queue') or []; item = next((x for x in q if x.get('id') == qid), None)
                if item: q.remove(item)
                return item
            item = self.edit(f)
            if not item: raise Oops('这一条已经不在排队里了（可能刚发出去）：刷新看看')
            text = item.get('text') or ''
            try: files = self.check_files(item.get('files')); images = self.check_images(item.get('images'))
            except Oops as e:
                self.add(role='note', text=f'排队的一条没发出去：{e}'); return {'sent': None}
            c = slash.classify(text, engine.chosen()) if text else {'kind': 'text'}
            if c['kind'] == 'app': return self.app_command(c, text)
            if self.busy():
                if files: text = (text + '\n' if text else '') + '（ThinkCut：这句带的文件已经放进项目：' + '、'.join(x['path'] for x in files) + '）'
                return {'now': item['id'], **self.interject(text, images, c, item=item)}
            return {'now': item['id'], **self._start(text, files, images, c)}

    def next(self):
        """发队列里的第一条（自动接着发，或停了以后用户点“发下一条”）。没有就什么也不做。"""
        with self.lock:
            if self.busy() or (self.runner and self.runner.busy()): raise Oops('AI 还在忙：做完会自动发下一条')
            def f(d):
                q = d.get('queue') or []
                return q.pop(0) if q else None
            item = self.edit(f)
            if not item: return {'sent': None}
            try:
                text = item.get('text') or ''; files = self.check_files(item.get('files')); images = self.check_images(item.get('images'))
            except Oops as e:
                self.add(role='note', text=f'排队的一条没发出去：{e}'); return {'sent': None}
            c = slash.classify(text, engine.chosen()) if text else {'kind': 'text'}
            if c['kind'] == 'app': return self.app_command(c, text)
            r = self._start(text, files, images, c, extra={'queued': True}); return {'sent': item['id'], **r}

    def _wait_then_next(self, still_busy):
        if self.waiter and self.waiter.is_alive(): return
        def w():
            while still_busy(): time.sleep(0.3)
            with contextlib.suppress(Oops): self.next()
        self.waiter = threading.Thread(target=w, daemon=True); self.waiter.start()

    # ---------- 插话 ----------
    def interject(self, text, images, c, item=None):
        """AI 正在回复时把这句话现在送进去：能真插的（Claude）送进正在跑的这一轮；不能的（Codex）停下这一轮、带着这句话接着同一条会话跑。"""
        g = gate(text) if text else []
        if g:                                    # 插话里说“导出吧”这些也一样不交给 AI
            self.add(role='me', text=text, inter='拦下'); act = [{'label': label, 'col': col} for _, _, col, label in g if col]
            self.add(role='note', text='\n\n'.join(x[1] for x in g), gate=g[0][0], actions=act); return {'gate': g[0][0]}
        base = c.get('send') or text or '（没写字，只贴了图）'
        msg = engine.with_images(base, self.image_paths(images)) if images else base
        lv = self.live; mid = self.cur_mid
        if lv and lv.say('（用户在你干活时插了一句话，先看这句，再决定手上的事怎么接着做：）\n' + msg):
            me = self.add(role='me', text=text, inter='插入', before=mid, **({'images': images} if images else {}))
            if mid: self._step(mid, f'你插了一句：{engine.first_line(text or "（图片）", 60)}（已送进去，它做完手上这一步就看到）', kind='inter')
            return {'id': me['id'], 'inter': 'live'}
        if lv:                                   # 这一轮刚好做完、AI 在收尾不收话了：排到下一条最先发，并说清楚（2026-12-01：以前悄悄换个号重排，用户看着像点了没反应）
            if item: self.edit(lambda d: d.setdefault('queue', []).insert(0, item)); r = {'queued': item['id']}      # “现在发”的那条原样放回最前面
            else: r = self.enqueue(text, [], images, first=True)
            self.add(role='note', text=f'「{engine.first_line(text or "（图片）", 40)}」没能现在送进去：AI 这一轮已经说完、正在收尾，不再收话了。它排在队列最前面，AI 做完会自动先发它；急的话点“停止”，再点“发下一条”。')
            return {**r, 'inter': 'late'}
        me = self.add(role='me', text=text, inter='重跑', **({'images': images} if images else {}))
        self.restart = {'text': base, 'images': images}
        engine.kill(self.proc)
        return {'id': me['id'], 'inter': 'restart'}

    def app_command(self, c, text):
        """ThinkCut 自己做的斜杠命令：/stop /clear /model /help /settings。"""
        name, arg = c['name'], c['arg']; eid = engine.chosen(); st = engine.engine_status(eid)
        if name == 'stop':
            was = self.busy()
            if was: self.stop()
            self.add(role='me', text=text); self.add(role='note', text='停下了。' if was else '现在 AI 没在回复，不用停。'); return {'app': name}
        if name == 'clear':
            if self.busy(): raise Oops('AI 正在回复：先 /stop 再 /clear')
            self.clear()
            for e in engine.ENGINES: self.sessions.drop(e)
            self.add(role='note', text='对话清空了。下一句 AI 新开一条会话（不记得前面说过的）' + ('；“提交 AI”也从新会话开始。' if self.kind == 'project' else '。'))
            return {'app': name}
        self.add(role='me', text=text)
        if name == 'help':
            self.add(role='note', text=slash.help_text(eid, st['name'])); return {'app': name}
        if name == 'settings':
            self.add(role='note', text='在设置里选 AI、填模型、配豆包和蚁小二。', actions=[{'label': '打开设置', 'go': 'settings'}]); return {'app': name}
        # model
        if not arg:
            m = engine.model_of(eid)
            self.add(role='note', text=f'现在用 **{st["name"]}**，模型：**{m or "它自己的默认"}**（右上角／设置里选的，对话一直用它，你不换它就不换）。换模型：/model 模型名（/model 默认 恢复）；换 AI 到设置里。',
                     actions=[{'label': '打开设置', 'go': 'settings'}]); return {'app': name}
        want = '' if arg in ('默认', '恢复默认') else arg
        try: engine.set_model(eid, want)
        except ValueError as e:
            self.add(role='note', text=f'没换：{e}'); return {'app': name}
        self.add(role='note', text=f'以后 {st["name"]} 用模型 **{want or "它自己的默认"}**（设置页里也改了；“提交 AI”也用它）。模型名你的账号用不了时，AI 会报错，再换一个。')
        return {'app': name}

    def stop(self):
        """用户点“停止”：结束 AI 进程（连同它起的子进程）和对话代办起的程序。"""
        self.stopping = True; t0 = time.time()
        while self.busy() and self.proc is None and time.time() - t0 < 5: time.sleep(0.05)      # 刚发出去、AI 还没起来：等它起来再停
        p = self.proc
        with contextlib.suppress(Exception):
            import sys
            sys.path.insert(0, str(engine.PROGRAM / 'bin')); import thinkcut_broker
            thinkcut_broker.stop_all(self.broker)
        engine.kill(p)
        t = self.thread
        if t: t.join(8)
        if t and t.is_alive():                   # 还没收住（极少见）：这一句先标成已停止，不让页面卡在“回复中”；后台那条线程收尾时不再改它
            mid = self.cur_mid
            if mid: self.update(mid, lambda m: m.update(state='已停止', live='', ended=now()) if m.get('state') == '回复中' else None)
            self.thread = None
        return {'stopped': True}

    def clear(self):
        """清空这段对话的记录（首页的连会话、接到的项目一起清；项目的会话和“提交 AI”共用，不清）。"""
        if self.busy(): raise Oops('AI 正在回复：先点“停止”再清空')
        def f(d):
            n = len(d['messages']); d['messages'] = []
            if self.kind == 'home': d.pop('sessions', None); d.pop('engine_last', None); d.pop('focus', None)
            return n
        return {'cleared': self.edit(f)}

    # ---------- 新开一段、旧的存档 ----------
    def arch_dir(self): return self.file.parent / ARCH

    def narch(self):
        try: return sum(1 for p in self.arch_dir().glob('*.json') if ARCH_NAME.fullmatch(p.stem))
        except OSError: return 0

    def archives(self):
        """以前的对话（新的在前）：[{id, title, started, ended, n}]。"""
        out = []
        for p in sorted(self.arch_dir().glob('*.json'), key=lambda q: (q.stat().st_mtime_ns, q.name), reverse=True):
            if not ARCH_NAME.fullmatch(p.stem): continue
            try: d = json.loads(p.read_text(encoding='utf-8'))
            except (OSError, ValueError): continue
            if not isinstance(d, dict): continue
            out.append({'id': p.stem, 'title': d.get('title') or '普通对话', 'started': d.get('started') or '', 'ended': d.get('ended') or '', 'n': len(d.get('messages') or [])})
        return {'ok': True, 'archives': out}

    def archive_get(self, aid):
        """翻看一段以前的对话（只读）：只认 对话存档 里程序起的名字。"""
        aid = str(aid or '')
        p = self.arch_dir() / f'{aid}.json'
        if not ARCH_NAME.fullmatch(aid) or not p.is_file(): raise Oops('没有这段以前的对话')
        try: d = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError): raise Oops('这段以前的对话读不了（文件坏了）') from None
        return {'ok': True, 'id': aid, 'title': d.get('title') or '普通对话', 'started': d.get('started') or '', 'ended': d.get('ended') or '',
                'messages': d.get('messages') or [], 'queue': d.get('queue') or []}

    def why_busy(self):
        """现在不能新开一段的原因（空串＝能开）。"""
        if self.busy(): return 'AI 正在对话里回复：等它做完，或先在对话栏点“停止”'
        if self.runner and self.runner.busy(): return 'AI 正在处理你在栏目里提交的意见：等它做完再点'
        return ''

    # ---------- 后台跑 AI ----------
    def prompt(self, eid, text, files, cont=False):
        a = engine.ENGINES[eid]; skill = engine.SKILL; prog = engine.PROGRAM
        edit = engine.SCRIPT; proj = prog / 'projects' / 'bin' / 'project.py'; trash = prog / 'bin' / 'thinkcut_trash.py'
        tmp = (self.file.parent if self.kind == 'project' else self.workdir()) / 'tmp'      # 在工作目录里面：Claude 的 Write 只放行工作目录（2026-11-28）
        with contextlib.suppress(OSError): tmp.mkdir(parents=True, exist_ok=True)
        habit = engine.habit_note(engine.workdir(self.job)) if self.kind == 'project' else engine.habit_note(ip=self.current()[0])
        common = f"""规矩（必须照做）：
1. 先读要用的技能说明：项目（开项、整理素材、存档） {prog}/projects/skills/thinkcut-project/SKILL.md，剪辑 {skill}/SKILL.md。{engine.HELPERS_NOTE}
2. 加素材：用户说了文件在哪，python3 "{edit}" workbench "<项目文件夹>" --add-material "路径1" "路径2"（复制进 01_原始素材，同名不覆盖、半截不留），再按 thinkcut-project 的规矩整理（分 A roll／B roll／音乐、改规范名字、登记素材清单、materials-check）。用户拖进来的文件程序已经放进 01_原始素材，下面会列出来。
3. 只认用户在页面上亲手点的：整片导出、上传／发布（蚁小二）、定稿、确认（可以／选这个／采纳）。用户在对话里要求这些，你不做，告诉他去哪一栏点哪个按钮。
4. {engine.keep_rules()}
5. 要用户选：回复最后单独一行写“选项：A 的说法｜B 的说法｜C 的说法”（每项是用户点了就会回你的那句话，写成大白话）。
6. 路径写完整（工作目录已经是对的）。连达芬奇的命令一条做完再跑下一条，不放后台同时跑。
7. 用中文大白话、简短，先说结果；运行命令时附的 description 也用中文（会显示在过程要点里）。临时文件放 {tmp}。
8. {engine.LANG}
9. {engine.tools_note(tmp)}
10. {engine.nav_note()}
11. 要用户看图、在几张图或样张里选：在回复里写出图片（或装图片的文件夹）的完整路径，图会直接显示在对话里，用户看了直接回你；不要叫用户自己去打开文件夹找。
12. 用户问进度（“到哪一步了”“还差什么”“现在什么情况”）：先现查再答，不凭前面对话的记忆——项目里：python3 "{edit}" workbench "<项目的审片台数据文件夹>" --list 看各栏待办，ls 看 01_原始素材 里现在有什么，有剪辑工程（job.json）的再 python3 "{edit}" status；首页：看各项目的 项目.json 和文件夹。然后按“做完的／等你的／下一步”三块说（2026-11-29 QA走查：素材已经放进来了，AI 凭记忆答“还没放”）。
13. {habit}"""
        if self.kind == 'task':
            from . import board
            pd = board.project_dir(self.job) or self.job.dir
            t = self.task
            head = f"""你是 ThinkCut · 思刻 的 AI 助手（{a.name}），现在是项目「{Path(pd).name}」的一个子任务：「{t.title if t else '子任务'}」。项目文件夹 {pd}，审片台数据 {self.job.dir}。
子任务是独立开的一段：用户和总管 AI 的总对话在别处，你看不到它的历史，也不需要——要用的都从项目文件里读；你做完最后说的那句话会转告总对话。
同一时间可能有别的子任务在做这个项目的别的活（封面、动画、导航条、B-roll……）：只做你这一件，不动别的栏目的东西。写达芬奇的命令、渲染会自动排队（打印“排队等它做完”是正常的：别中断、别换办法绕，等它接着跑）。
用户可能点开这个子任务看你做事、插话、排队补充要求，照他新说的调整。做完用一两句中文大白话说结果、要用户去哪一栏看什么。
审片台命令：python3 "{edit}" workbench "{self.job.dir}" <参数>（读各栏意见 --list、发布、回复都用它）。
{engine.decided_note(pd, self.job.dir)}"""
        elif self.kind == 'project':
            from . import board
            pd = board.project_dir(self.job) or self.job.dir
            decided = engine.decided_note(pd, self.job.dir)
            head = f"""你是 ThinkCut · 思刻 的 AI 助手（{a.name}）。用户在审片台的对话框里跟你说话，你说的话会一边出一边显示给他。
这段对话属于项目「{Path(pd).name}」（项目文件夹 {pd}，审片台数据 {self.job.dir}），和用户在栏目里点“提交 AI”是同一条会话：前面做过的事你都记得。
这段对话只管这个项目：不读、不动别的项目的文件，也不聊别的项目（用户问别的项目或要开新项目，请他回首页的对话说）。这个项目里各栏的事你都能串起来管：文稿（口播文案）、口播精剪、动画、审片、封面、发布。
审片台命令：python3 "{edit}" workbench "{self.job.dir}" <参数>（读各栏意见 --list、发布、回复、交文稿改写建议 --rewrite 都用它）。
你是这个项目的总管：长活（做封面、做动画、出章节导航条、配 B-roll、写发布的简介和标签）开成子任务并行做，不占这段对话：python3 "{edit}" task start <种类> "<要求>" --dir "{self.job.dir}"（种类：{'、'.join(TASK_KINDS)}）。
子任务是独立的后台 AI，不带这段对话的历史、只读项目文件，所以“要求”写清用户要什么、要注意什么（没特别要求就写“按固定流程做”）。用户说“封面和导航条一起做”“这几件同时做”就各开一个，开完一句话告诉用户开了哪几个、进度看对话里的卡片；开了的活你自己不要再做一遍。
看子任务进度：python3 "{edit}" task list --dir "{self.job.dir}"。子任务做完，结果会在用户下一句话里告诉你。用户说的是小事（改个字、问进度）就自己直接做，不开子任务。
{decided}"""
        else:
            roots = '、'.join(str(r) for r in self.roots()) or '（没找到）'; ip, here = self.current()
            where = f' --root "{here}"' + (f' --ip "{ip}"' if ip else '') if here else ''
            head = f"""你是 ThinkCut · 思刻 的 AI 助手（{a.name}）。用户在首页的对话框里跟你说话（不在某个项目里），你说的话会一边出一边显示给他。
放项目的文件夹（各个 IP）：{roots}。项目文件夹里有 项目.json；做完的在 finish/ 里。
这段对话专门管首页：开项、在项目之间查找和比较、看哪些项目在等用户、存档、移到 finish 这些跨项目的事。你在这里只读项目文件，不用 Write／Edit 改任何项目文件夹（开项、存档用 project.py；首页对话里程序只让跑 project.py、挪进回收站、IP 配置和素材库这几个）。
首页现在看的是 IP「{ip or '默认'}」，项目在 {here or roots}。
开项：python3 "{proj}" init "6 位编号 题目"{where}（编号用今天的日期 {time.strftime('%y%m%d')}，撞号程序自动顺延；建好文件夹和达芬奇库，打印出项目文件夹）。存档、整理检查也用 python3 "{proj}" <命令> "<项目文件夹>"。
要动哪个项目，先说清楚是哪个（拿不准就用“选项：”让用户挑）。某一个项目里面的事（加素材、整理素材、文稿、口播精剪、动画、审片、封面、发布）不在首页做，免得几个项目混在一段对话里：开项以后、或认准是哪个项目以后，在回复最后单独一行写“转到项目：<项目文件夹完整路径>”，程序会把用户这句话带进那个项目自己的对话，用户点“进入项目”就在那边接着做。"""
        system = head + '\n' + common + '\n用户的话可能以斜杠命令开头（如 /goal、/thinkcut:thinkcut-project）：那是用户要用这个命令，照命令做，规矩照旧。'
        lines = [text or '（没写字，只放了文件）']
        seen = self.__dict__.setdefault('_habit', {})           # 接着的会话只认第一轮的系统提示（2026-11-30 实测 Claude --resume）：经验中途变了（或服务重启过不知道它看到的是哪版），在这句话里补一次
        rules = self.__dict__.setdefault('_rules', {})          # 固定规矩整段也一样（2026-12-02：0.3.4 放开时间线里删轨，接着的会话还按第一轮的旧规矩说“删不了”，叫用户手动删）：
        sig = hashlib.sha1(system.encode('utf-8')).hexdigest()  #   规矩变了（或服务重启过不知道它看到的是哪版）就把新规矩整段补进这句话，并说清以前按旧规矩说做不到的要重新判断
        if self.sessions.get(eid) and rules.get(eid) != sig:
            lines.append('（ThinkCut：程序更新过，固定规矩以下面这一版为准；以前对话里按旧规矩说过“做不到、被拦”的事，按这一版重新判断，能做就直接做：）\n' + system)
        elif self.sessions.get(eid) and seen.get(eid) != habit: lines.append('（ThinkCut：用户采纳的经验刚更新，固定规矩里“我的经验”那条以这一版为准：' + habit + '）')
        seen[eid] = habit; rules[eid] = sig
        if self.tasks:                                          # 子任务的结果（做完、出错）补给总管 AI；还在做的列一下
            lines += self.tasks.news_for_prompt()
        if files:
            pd = self.material_project()
            lines.append(f'（ThinkCut：用户拖进来的文件，程序已经放进项目「{Path(pd).name}」：）')
            lines += [f'  {pd}/{x["path"]}（{x["size"] / 1024 / 1024:.1f} MB）' for x in files]
        return system, '\n'.join(lines)

    def _run(self, mid, text, files, eid, images=None, cont=False):
        me = threading.current_thread(); state = ''
        try:
            while True:
                self.cur_mid = mid
                state = self._turn(mid, text, files, eid, cont, images)
                r = self.restart
                if not r or self.stopping: break
                self.restart = None              # 插话（停下重跑）：接着同一条会话，把这句话发过去
                st = engine.engine_status(eid)
                mid = self.add(role='ai', text='', live='', steps=[], state='回复中', engine=eid, name=st['name'], inter=True)['id']
                text = '（用户在你干活时插了一句话，刚才那一轮被停下了；你已经做过的事都在会话里。先看这句，再决定刚才的事怎么接着做：）\n' + r['text']
                files, images, cont = None, r['images'], True
        except Exception as e:          # 出了没料到的错：这一条写出错，不卡在“回复中”
            state = '出错'; why = f'对话出错：{type(e).__name__}：{e}'
            self.update(mid, lambda m: m.update(state='出错', text=m.get('text') or '', error=why, live=''))
        finally:
            self.live = None
            self.alive()
            if self.on_end:
                with contextlib.suppress(Exception): self.on_end(state)
            if state == '完成' and self.thread is me and (self.load().get('queue')):      # 这一句好好做完了：接着发排队的下一条
                self._wait_then_next(lambda: me.is_alive() or (self.runner and self.runner.busy()))

    def _turn(self, mid, text, files, eid, cont, images=None):
        a = engine.ENGINES[eid]; exe = a.find()
        sess = self.sessions.get(eid); session = sess
        self.update(mid, lambda m: m.update(resumed=bool(session)))
        p = self.prompt(eid, text, files, cont)
        imgs = self.image_paths(images)
        before = self._tidy_before()
        state, err, final = self._exec(a, exe, p, session, eid, mid, imgs)
        if state == '出错' and session and not (self.load_msg(mid) or {}).get('said'):          # 接不上上次的会话：新开一条再试一次
            self.sessions.drop(eid); self._step(mid, '上次的会话接不上，新开一条重试')
            state, err, final = self._exec(a, exe, p, None, eid, mid, imgs)
        body, opts, focus = parse_tail(final)
        new_focus = None
        try: pics = self.find_pics(body)
        except Exception: pics = []
        if focus and self.kind == 'home' and state == '完成':
            new_focus = self.set_focus(focus)
            if isinstance(new_focus, str): self._step(mid, new_focus); new_focus = None
        def done(m):
            if m.get('state') != '回复中': return            # 停止时已经标过了（见 stop）
            m['state'] = state; m['live'] = ''; m['ended'] = now()
            if body: m['text'] = body
            elif state == '完成' and not m.get('text'): m['text'] = '（做完了，没多说什么）'
            if opts: m['options'] = opts
            if pics: m['pics'] = pics
            if err: m['error'] = err
            if err and state == '出错': m['actions'] = [{'label': '打开设置', 'go': 'settings'}]
        self.update(mid, done)
        tidied = self._tidy_after(before)               # 先把这一条标成做完，再收时间线（导出 DRT 要几秒）
        if tidied: self.add(role='note', text=tidied, tidy=True)
        if state == '被插话打断': return state
        if new_focus:                       # 转到项目（2026-11-27 用户：首页对话专管首页，项目的事在项目自己的对话里，不混）
            carried = self.handoff(new_focus, text) if not cont else False
            self.add(role='note', text=f'项目「{new_focus.name}」里面的事转到它自己的对话了' + ('（你刚才这句话已经带过去）' if carried else '') + '：点“进入项目”，在那边接着说。',
                     actions=[{'label': '进入项目', 'open': str(new_focus), 'chat': 1}])
        return state

    def _tidy_before(self):
        """这一轮开始前记一份达芬奇里的时间线（项目对话才有 tidy，见 workbench.Tidy；出错就当没记）。"""
        try: return self.tidy.before() if self.tidy else None
        except Exception: return None

    def _tidy_after(self, before):
        """这一轮做完收一次时间线，返回给用户看的一句话（没动就空串）。"""
        try: return self.tidy.after(before, self.last_log) if self.tidy else ''
        except Exception: return ''

    def load_msg(self, mid):
        return next((m for m in self.load()['messages'] if m['id'] == mid), None)

    def handoff(self, pd, text):
        """首页 → 项目：把用户在首页说的这句话带进那个项目的对话记录（一条“从首页转过来”，带“接着做这件事”按钮，点了才发给项目的 AI）。"""
        if not self.open_job: return False
        try:
            job = self.open_job(pd); f = job.dir / '审片工作台' / FILE
            other = Chat('project', f, lambda: pd, lambda: [], f.parent / '代办-对话', None, job=job)
            other.add(role='note', text=f'从首页转过来：你在首页说的「{engine.first_line(text, 200)}」。这个项目的事在这里接着做。',
                      actions=[{'label': '接着做这件事', 'send': text}], origin='首页')
            return True
        except Exception:
            return False

    def set_focus(self, path):
        """首页对话转到一个项目：只认片子文件夹里的真项目（有 项目.json）。返回项目路径，或一句不行的原因。"""
        p = Path(os.path.expanduser(path))
        try: p = p.resolve()
        except OSError: return f'没接上：{path} 不对'
        if not (p / '项目.json').is_file(): return f'没接上：{p} 不是项目文件夹（没有 项目.json）'
        roots = [Path(r).resolve() for r in self.roots()]
        if not any(r in p.parents for r in roots): return f'没接上：{p} 不在放项目的文件夹里'
        self.edit(lambda d: d.update(focus=str(p))); return p

    def _step(self, mid, text, kind='step'):
        def f(m):
            st = m.setdefault('steps', []); t = engine.first_line(text, 140)
            if st and st[-1]['kind'] == kind and st[-1]['text'].split(' ×')[0] == t:
                n = int((st[-1]['text'].split(' ×')[1:] or ['1'])[0]) + 1; st[-1].update(at=now(), text=f'{t} ×{n}')
            else: st.append({'at': now(), 'kind': kind, 'text': t})
            m['steps'] = st[-STEPS:]; m['said'] = True
        self.update(mid, f); self.alive()

    def _exec(self, a, exe, text, session, eid, mid, images=()):
        system, msg = text
        live = a.live_input
        argv, new = a.command(exe, msg, self.workdir(), session, self.writable(), engine.model_of(eid), stream=True, system=system, images=() if live else images, live=live)
        lv = engine.Live(a, engine.with_images(msg, images) if images else msg) if live else None
        if new: self.sessions.put(eid, new)
        log = self.file.parent / 'AI记录' / f'{time.strftime("%Y%m%d-%H%M%S")}-{"子任务" if self.kind == "task" else "对话"}-{eid}.jsonl'
        self.last_log = log
        got = {'final': '', 't': 0.0, 'live': '', 'compact': ''}

        def flush(force=False):
            if force or time.time() - got['t'] > 0.25:
                got['t'] = time.time(); v = got['live']; self.update(mid, lambda m: m.update(live=v))

        def on(kind, val):
            if kind == 'session': self.sessions.put(eid, val)
            elif kind == 'compact':
                got['compact'] = val; self._step(mid, f'压缩了前面的对话：{val}')
                got['final'] = f'压缩好了：前面的对话从 {val.replace(" → ", " 压到 ")}，要点 AI 还记着，接着说就行。'
                self.update(mid, lambda m: m.update(text=got['final'], live=''))
            elif got['compact'] and kind in ('say', 'delta', 'final'): pass        # 压缩后重放的旧回复，不当新的
            elif kind == 'delta': got['live'] += val; flush()
            elif kind == 'say':
                got['final'] = val; got['live'] = ''
                if lv and engine.english(val) and not got.get('nudged'):          # 中途说了英文：送一句提醒进去（2026-12-01），一轮只提醒一次
                    got['nudged'] = lv.say(engine.ZH_NUDGE)
                def f(m):
                    if m.get('text'): m.setdefault('steps', []).append({'at': now(), 'kind': 'say', 'text': engine.first_line(m['text'], 140)})
                    m['text'] = val; m['live'] = ''; m['said'] = True
                self.update(mid, f)
            elif kind == 'step' and val:
                self._step(mid, val)
            elif kind == 'heard' and val.startswith('（用户在你干活时插了一句话'):
                self._step(mid, 'AI 看到了你插的话', kind='inter')
            elif kind == 'final': got['final'] = val
        self.workdir().mkdir(parents=True, exist_ok=True)
        def keep(p):
            self.proc = p
            if self.stopping: engine.kill(p)          # 起来之前用户已经点了停止
        self.proc = None; self.live = lv
        env = a.env(exe, self.job, {'home': 'home', 'task': 'task'}.get(self.kind, 'chat'))      # 导出、上传在程序入口拦（子任务另外能写简介标签：thinkcut_broker.task_policy）
        if self.task: env.update(self.task.env())                                  # 子任务：等达芬奇／等渲染时写个记号（卡片上显示）
        code, err, tail = engine.run_once(a, argv, self.workdir(), env, log, on, keep, live=lv)
        self.live = None
        if code is None: return '出错', engine.humane(eid, err), ''
        if self.stopping: return '已停止', '', got['final']
        if self.restart: return '被插话打断', '', got['final']
        if code != 0 or err: return '出错', engine.humane(eid, err or '\n'.join(tail), code), got['final']
        return '完成', '', got['final']


class ProjectSessions:
    """项目对话的会话号：和“提交 AI”共用 审片工作台/AI引擎.json 的 sessions（换了引擎就新开，和 Runner 一样）。"""

    def __init__(self, job): self.job = job

    def get(self, eid):
        rec = engine.load(self.job)
        if rec.get('engine_last') and rec.get('engine_last') != eid: return None
        return ((rec.get('sessions') or {}).get(eid) or {}).get('id')

    def put(self, eid, sid):
        rec = engine.load(self.job)
        if rec.get('engine_last') and rec['engine_last'] != eid: rec['sessions'] = {}
        rec.setdefault('sessions', {})[eid] = {'id': sid, 'at': now()}; rec['engine_last'] = eid; engine.save(self.job, rec)

    def drop(self, eid):
        rec = engine.load(self.job); (rec.get('sessions') or {}).pop(eid, None); engine.save(self.job, rec)


class HomeSessions:
    """首页对话的会话号：存在首页对话记录里。"""

    def __init__(self, chat): self.chat = chat

    def get(self, eid):
        d = self.chat.load()
        if d.get('engine_last') and d['engine_last'] != eid: return None
        return ((d.get('sessions') or {}).get(eid) or {}).get('id')

    def put(self, eid, sid):
        def f(d):
            if d.get('engine_last') and d['engine_last'] != eid: d['sessions'] = {}
            d.setdefault('sessions', {})[eid] = {'id': sid, 'at': now()}; d['engine_last'] = eid
        self.chat.edit(f)

    def drop(self, eid): self.chat.edit(lambda d: (d.get('sessions') or {}).pop(eid, None))


def for_project(job, runner=None, alive=lambda: None):
    d = job.dir / '审片工作台'
    c = Chat('project', d / FILE, lambda: engine.workdir(job), lambda: engine.writable_dirs(job), d / '代办-对话', ProjectSessions(job),
             job=job, runner=runner, alive=alive)
    return c


def home_dir():
    """首页对话放哪：程序数据文件夹 ThinkCut/首页对话（THINKCUT_HOME_CHAT 可换，测试用）。"""
    if os.environ.get('THINKCUT_HOME_CHAT'): return Path(os.environ['THINKCUT_HOME_CHAT'])
    return engine.settings_file().parent / '首页对话'


def for_home(roots, open_job, alive=lambda: None, current=lambda: (None, None)):
    """current()：首页现在看的 (IP, 片子文件夹)——开项建在这里。"""
    d = home_dir(); work = d / '工作区'
    c = Chat('home', d / FILE, lambda: work, lambda: [work, Path(tempfile.gettempdir())], d / '代办', None, roots=roots, alive=alive, open_job=open_job, current=current)
    c.sessions = HomeSessions(c)
    return c


def broker_roots_home(c):
    """首页对话的代办收哪些路径：工作区、临时目录、各个放项目的文件夹（开项、存档要写到那里；代办只跑 project.py 和挪进回收站）。"""
    return [c.workdir(), Path(tempfile.gettempdir()), *[Path(r) for r in c.roots()]]


def skills_plugin():
    """ThinkCut 技能插件文件夹（2026-11-28 起挪到 aitools.plugin_dir，Claude 后台每次都带上；这里留个名字给老调用）。"""
    from . import aitools
    return aitools.plugin_dir()
