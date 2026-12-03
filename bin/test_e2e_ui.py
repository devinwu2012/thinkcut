#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""界面端到端检查（2026-11-29 QA走查）：无头 Chrome 在真页面上真点、真按键，后面是替身达芬奇和替身 AI。bin/test_all.py 会跑。

以前的测试都是直接调接口，页面上按钮被盖住、点了没反应、提示没出来都查不到（261114：审片栏和达芬奇对不上、“采纳”被小卡盖住）。
这里走三段：
  1. 审片台：达芬奇开错 → 提示条 → 播放被拦 → “切到审核线” → 播放、空格、点字跳转；章节导航条入口；对话侧栏（说话、导出被拦、AI 回复里提到的样张直接显示，2026-12-01）；
     文稿栏（贴稿分标题、版本浮层、对全文提意见、提交 AI、AI 小卡不挡按钮）。
  2. 换口播以后：“审核线要重建”提示和“让 AI 重建审核线”；没有导航条时“添加章节导航条”。
     封面栏、动画栏没开始：“开始做…”主按钮，总对话忙时也能点、点了开子任务（对话栏切到子任务、总对话里一张卡片）；排队的“现在发”；“以前的对话”翻看做完的子任务（2026-12-01）。
  3. 首页：看得到项目、看板／列表、新建项目后进文稿栏；在空文稿里贴稿自动分标题、版本浮层。

  python3 bin/test_e2e_ui.py              跑（约 1 分钟）
  python3 bin/test_e2e_ui.py --shots 文件夹   顺便截图（没过的那一步一定截）
没装 node 或 Chrome（Chromium、Edge 也行）时跳过并说明，算通过：GitHub 的测试机、用户的 Mac 都有。连真达芬奇的检查是另一条命令：bin/check_real.py。
"""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'studio' / 'skill' / 'thinkcut-edit' / 'scripts'))
os.environ['THINKCUT_NO_OPEN'] = '1'; os.environ.setdefault('THINKCUT_NO_KEYCHAIN', '1'); os.environ.setdefault('PYTHONUTF8', '1')
MJS = ROOT / 'bin' / 'e2e_ui.mjs'


def node():
    extra = [str(Path.home() / '.local/bin'), '/opt/homebrew/bin', '/usr/local/bin']
    return shutil.which('node', path=os.pathsep.join([os.environ.get('PATH', ''), *extra]))


def drive(steps, shots=None, timeout=240):
    """跑一串步骤，返回 (每步结果, 退出码, 出错的话)。"""
    job = {'steps': steps, **({'shots': str(shots)} if shots else {})}
    r = subprocess.run([node(), str(MJS), json.dumps(job, ensure_ascii=False)], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    rows = [json.loads(x) for x in r.stdout.splitlines() if x.startswith('{')]
    return [x for x in rows if not x.get('done')], r.returncode, r.stderr.strip()


class FakeDV:
    """替身达芬奇：先开着别人的工程；点了“切到审核线”以后就对了。记下播放、跳转、切换了几次。"""
    def __init__(s, W): s.W, s.wrong, s.plays, s.gotos, s.switched, s.t = W, True, 0, [], 0, 3.0
    def _check(s):
        if s.wrong: raise s.W.Wrong('达芬奇开着的工程是「别人的片子」，不是这个项目的「测试工程」', wrong='project', now_project='别人的片子', now_timeline='时间线 1', want_timeline='v1_卡点审核', want_kind='审核线')
    def status(s): s._check(); return {'timeline': 'v1_卡点审核', 'project': '测试工程', 'line': '审核线', 'page': 'edit', 'rendering': False, 't': s.t, 'dur': 30.03}
    def goto(s, t): s._check(); s.gotos.append(t); s.t = t; return {'t': t}
    def toggle_play(s): s._check(); s.plays += 1; return {'ok': True}
    def switch(s): s.wrong = False; s.switched += 1; return {**s.status(), 'switched': 'v1_卡点审核', 'kind': '审核线'}
    def still(s, out): raise s.W.Oops('替身达芬奇不截图')


VIS = "(e=>!!e&&!e.hidden&&e.getBoundingClientRect().width>0&&e.checkVisibility({visibilityProperty:true,opacityProperty:true}))"      # 看得见：没藏、有大小、没被上层设成透明或不可见
MSGS = "document.getElementById('tcMsgs').innerText"
PASTE = '## 标题\\n\\n装修细节为什么做不到位\\n\\n## 口播正文\\n\\n第一段说施工队答应了没改。\\n\\n第二段说灯光要到现场调。'


def bench_steps(base, pics):
    return [
        # —— 审片栏：达芬奇开错 ——
        {'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'},
        {'name': '达芬奇开着别的工程：审片栏出提示条，写明开着什么', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('rvbar'))&&document.getElementById('rvbar').innerText.includes('别人的片子')"},
        {'name': '提示条上有“切到审核线”', 'do': 'wait', 'expr': "!!document.querySelector('#rvbar [data-rv=switch]')&&document.querySelector('#rvbar [data-rv=switch]').textContent==='切到审核线'"},
        {'name': '开错时点播放', 'do': 'click', 'sel': '#play'},
        {'name': '开错时点播放：不播，页面说原因', 'do': 'wait', 'expr': "document.getElementById('toast').textContent.includes('达芬奇没播')"},
        {'name': '点“切到审核线”', 'do': 'click', 'sel': '#rvbar [data-rv=switch]'},
        {'name': '切过去以后提示条收起，栏名旁写达芬奇正放的线', 'do': 'wait', 'expr': f"document.getElementById('rvbar').hidden&&{VIS}(document.getElementById('dvline'))&&document.getElementById('dvline').textContent.includes('v1_卡点审核')"},
        {'name': '点播放', 'do': 'click', 'sel': '#play', 'after': 700},
        {'name': '按空格（焦点不在输入框）', 'do': 'js', 'code': "(document.activeElement&&document.activeElement.blur(),true)"},
        {'name': '按空格', 'do': 'key', 'key': ' ', 'code': 'Space', 'after': 700},
        {'name': '点全文里的字', 'do': 'click', 'sel': '.say-text', 'after': 700},
        # —— 2026-12-03 事项卡上“▶ 达芬奇 m:ss”：一点达芬奇就跳到那一帧 ——
        {'name': '记一条 0:12.3 的意见', 'do': 'js', 'code': "(async()=>{await post('/api/markrange',{span:[0,2],t:12.3,t_end:13,quote:G.slice(0,2),text:'端到端：跳达芬奇'});await load(true);return true})()"},
        {'name': '点顶栏状态按钮打开事项', 'do': 'click', 'sel': '#stbtn'},
        {'name': '这条意见的卡上有“▶ 达芬奇 0:12.3”', 'do': 'wait', 'expr': f"[...document.querySelectorAll('#ops .thjump')].some(b=>{VIS}(b)&&b.textContent.includes('0:12.3'))"},
        {'name': '点“▶ 达芬奇 0:12.3”', 'do': 'click', 'sel': '#ops .thjump', 'text': '▶ 达芬奇 0:12.3'},
        {'name': '达芬奇跳到 12.3 秒，审片栏跟过去', 'do': 'wait', 'expr': "Math.abs(T-12.3)<0.05"},
        # —— 待提交的意见能取消（2026-12-03 用户：“这里应该有取消的按钮”）：空的直接去掉、能撤销 ——
        {'name': '再记一条空的意见（0:20），记下待提交有几张', 'do': 'js', 'code': "(async()=>{const r=await post('/api/markrange',{span:[2,4],t:20,t_end:21,quote:G.slice(2,4),text:''});window.__mid=r.id;await load(true);window.__n0=D.things.filter(c=>c.group==='待提交').length;TOPEN.add('#'+r.id);openThings();renderOps();return window.__n0>=2})()"},
        {'name': '卡上有“取消这条”', 'do': 'wait', 'expr': f"{VIS}(document.querySelector(`#ops .op[data-c=\"${{window.__mid}}\"] .cancel`))"},
        {'name': '点“取消这条”', 'do': 'click', 'sel': '#ops .op .cancel', 'text': '取消这条'},
        {'name': '待提交少了一张，底下有“撤销”', 'do': 'wait', 'expr': f"D.things.filter(c=>c.group==='待提交').length===window.__n0-1&&!D.markers.some(m=>m.id===window.__mid)&&{VIS}(document.getElementById('undoBtn'))"},
        {'name': '点“撤销”', 'do': 'click', 'sel': '#undoBtn'},
        {'name': '这条回来了', 'do': 'wait', 'expr': "D.markers.some(m=>m.id===window.__mid)&&D.things.filter(c=>c.group==='待提交').length===window.__n0"},
        {'name': '收起事项', 'do': 'click', 'sel': '#stbtn'},
        # —— 章节导航条入口（有文字初稿、还没出条） ——
        {'name': '导航条：显示“文字初稿 N 章”', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('navst'))&&document.getElementById('navst').textContent.includes('文字初稿')"},
        {'name': '点“确认文字，出导航条”', 'do': 'click', 'sel': '#navadd', 'text': '确认文字，出导航条'},
        {'name': '对话侧栏自己打开，切到“出章节导航条”子任务', 'do': 'wait', 'expr': f"document.getElementById('tcChat').classList.contains('open')&&document.getElementById('tcScope').innerText.includes('子任务：出章节导航条')&&{MSGS}.includes('出章节导航条（审片台按钮）')"},
        {'name': '子任务里 AI 回了话', 'do': 'wait', 'expr': f"[...document.querySelectorAll('#tcMsgs .ai')].some(x=>!x.querySelector('.caret')&&x.querySelector('.txt'))", 'ms': 30000},
        {'name': '点“← 总对话”', 'do': 'click', 'sel': '#tcScope [data-back]'},
        {'name': '总对话里有这个子任务的卡片', 'do': 'wait', 'expr': f"{VIS}(document.querySelector('#tcMsgs .tcard'))&&document.querySelector('#tcMsgs .tcard').innerText.includes('出章节导航条')"},
        # —— 对话侧栏：导出只认页面 ——
        {'name': '点对话输入框', 'do': 'click', 'sel': '#tcText'},
        {'name': '在对话里说“导出吧”', 'do': 'type', 'text': '导出吧'},
        {'name': '回车发送', 'do': 'key', 'key': 'Enter', 'code': 'Enter'},
        {'name': '对话里说导出：程序直接回“要在页面上亲手点”，给“去审片栏”', 'do': 'wait', 'expr': f"{MSGS}.includes('导出整片要你在页面上亲手点')&&[...document.querySelectorAll('#tcMsgs button')].some(b=>b.textContent.includes('去审片栏'))"},
        # —— AI 回复里提到的样张直接显示（2026-12-01 用户：“abc样式我看不到啊”） ——
        {'name': '等总对话空下来', 'do': 'wait', 'expr': f"!{VIS}(document.getElementById('tcStop'))", 'ms': 30000},
        {'name': '点对话输入框', 'do': 'click', 'sel': '#tcText'},
        {'name': '让 AI 给看样张', 'do': 'type', 'text': f'看样张 {pics}'},
        {'name': '回车发送', 'do': 'key', 'key': 'Enter', 'code': 'Enter'},
        {'name': 'AI 回复下面出三张样张缩略图，文件名对得上 A/B/C，图真的加载出来了', 'do': 'wait', 'ms': 20000,
         'expr': "(()=>{const f=[...document.querySelectorAll('#tcMsgs .ai .pic')];return f.length===3&&f.map(x=>x.innerText.trim()).join()==='A_深海蓝.png,B_标题蓝.png,C_实黑.png'&&f.every(x=>x.querySelector('img').complete&&x.querySelector('img').naturalWidth>0)})()"},
        {'name': '选项按钮也在', 'do': 'wait', 'expr': "[...document.querySelectorAll('#tcMsgs .opt')].map(b=>b.textContent).join()==='A 深海蓝,B 标题蓝,C 实黑'"},
        {'name': '截图', 'do': 'shot', 'file': '对话栏_AI回复里的样张.jpg'},
        {'name': '点第二张样张', 'do': 'click', 'sel': '#tcMsgs .ai .pic:nth-child(2) img'},
        {'name': '大图打开', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('tcLb'))&&document.querySelector('#tcLb img').naturalWidth>0&&decodeURIComponent(document.querySelector('#tcLb img').src).includes('B_标题蓝.png')"},
        {'name': '点大图关掉', 'do': 'click', 'sel': '#tcLb'},
        {'name': '大图关了', 'do': 'wait', 'expr': "document.getElementById('tcLb').hidden"},
        {'name': '关对话侧栏', 'do': 'click', 'sel': '#tcChatBtn'},
        {'name': '对话侧栏收起了', 'do': 'wait', 'expr': "!document.getElementById('tcChat').classList.contains('open')"},
        # —— 文稿栏 ——
        {'name': '切到文稿栏', 'do': 'js', 'code': "(location.hash='#写稿',true)"},
        {'name': '文稿栏显示出正文', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('wbody'))&&document.getElementById('wbody').innerText.trim().length>5"},
        {'name': '点“对全文提意见”', 'do': 'click', 'sel': '#wall'},
        {'name': '写一条意见', 'do': 'type', 'text': '开头再直接一点（等一会儿）'},   # 替身 AI 做 8 秒：小卡只在 AI 干活时出现
        {'name': '点空白处（意见自动保存）', 'do': 'click', 'sel': '[data-sum="写稿"]'},
        {'name': '主按钮变成“提交 AI（1）”', 'do': 'wait', 'expr': "[...document.querySelectorAll('button')].some(b=>b.getBoundingClientRect().width>0&&b.textContent.trim().startsWith('提交 AI（1'))"},
        {'name': '点“提交 AI（1）”', 'do': 'click', 'sel': 'button', 'text': '提交 AI（1'},
        # —— 2026-12-03 统一事项栏：顶栏状态按钮写三组数；右下角不再弹小卡；点开右边“事项”，提交 AI 的这一批、文稿的意见都在 ——
        {'name': '顶栏状态按钮写“AI 在做”', 'do': 'wait', 'expr': "!!document.querySelector('#stcount .s-a')", 'ms': 20000},
        {'name': '右下角不弹 AI 小卡', 'do': 'wait', 'expr': f"!{VIS}(document.getElementById('aiact'))"},
        {'name': '截图', 'do': 'shot', 'file': '审片台_文稿栏.jpg'},
        {'name': '点顶栏状态按钮', 'do': 'click', 'sel': '#stbtn'},
        {'name': '右边打开“事项”页签：AI 在做组里有提交 AI 的这一批和文稿的这条意见', 'do': 'wait', 'ms': 20000,
         'expr': f"document.getElementById('tcChat').classList.contains('tab-things')&&{VIS}(document.getElementById('ops'))&&document.getElementById('ops').innerText.includes('AI 在做')&&document.getElementById('ops').innerText.includes('提交 AI')&&document.getElementById('ops').innerText.includes('开头再直接一点')"},
        {'name': '点文稿这条意见的卡', 'do': 'click', 'sel': '#ops .th-h', 'text': '开头再直接一点'},
        {'name': '卡展开，有“去文稿看”', 'do': 'wait', 'expr': "!!document.querySelector('#ops .th.open [data-wgo]')"},
        {'name': '截图', 'do': 'shot', 'file': '审片台_事项栏.jpg'},
        {'name': '按 ⌘K：事项开着时切到对话', 'do': 'key', 'key': 'k', 'code': 'KeyK', 'mods': 4},
        {'name': '切到对话页签（侧栏还开着）', 'do': 'wait', 'expr': "document.getElementById('tcChat').classList.contains('open')&&!document.getElementById('tcChat').classList.contains('tab-things')"},
        {'name': '再点状态按钮', 'do': 'click', 'sel': '#stbtn'},
        {'name': '回到事项', 'do': 'wait', 'expr': "document.getElementById('tcChat').classList.contains('tab-things')"},
        {'name': '再点一次状态按钮收起', 'do': 'click', 'sel': '#stbtn'},
        {'name': '侧栏收起了', 'do': 'wait', 'expr': "!document.getElementById('tcChat').classList.contains('open')"},
    ]


def rebuild_steps(base):
    return [
        {'name': '打开审片栏（口播换过、还没有导航条）', 'do': 'open', 'url': base + '/#审核线'},
        {'name': '提示“口播换过了，审核线要重建”，写明旧审核线名', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('rvbar'))&&document.getElementById('rvbar').innerText.includes('审核线要重建')&&document.getElementById('rvbar').innerText.includes('v1_卡点审核')"},
        {'name': '没有导航条：出“添加章节导航条”', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('navadd'))&&document.getElementById('navadd').textContent==='添加章节导航条'"},
        {'name': '截图', 'do': 'shot', 'file': '审片栏_审核线要重建.jpg'},
        {'name': '点“让 AI 重建审核线”', 'do': 'click', 'sel': '#rvbar [data-rv=rebuild]'},
        {'name': '对话侧栏打开，里面是“口播换过了，审核线要重建…”', 'do': 'wait', 'expr': f"document.getElementById('tcChat').classList.contains('open')&&{MSGS}.includes('口播换过了，审核线要重建')"},
        {'name': 'AI 回了话', 'do': 'wait', 'expr': f"{MSGS}.includes('还在撰稿')", 'ms': 30000},
        {'name': '关对话侧栏', 'do': 'click', 'sel': '#tcChatBtn'},
        {'name': '点“添加章节导航条”', 'do': 'click', 'sel': '#navadd', 'text': '添加章节导航条'},
        {'name': '对话里是“给这个项目加章节导航条…”', 'do': 'wait', 'expr': f"{MSGS}.includes('给这个项目加章节导航条')"},
    ]


def colstart_steps(base):
    """封面栏、动画栏没开始：中间“开始做…”主按钮；总对话忙时也能点，点了开子任务（2026-12-01 子任务并行），对话栏切到子任务；
    回到总对话：原来的话都在、多一张卡片；排队的一条“现在发”当插话送进去；做完的子任务在“以前的对话”里翻。"""
    btn = "document.querySelector('.pane[data-col=\"动画\"] .colstart')"
    return [
        {'name': '打开动画栏（还没开始）', 'do': 'open', 'url': base + '/#动画'},
        {'name': '动画栏中间有“开始做动画”主按钮，写明开子任务', 'do': 'wait', 'expr': f"{VIS}({btn})&&{btn}.textContent==='开始做动画'&&{btn}.classList.contains('primary')&&!{btn}.disabled&&document.querySelector('.pane[data-col=\"动画\"] .emptycol').innerText.includes('子任务')"},
        {'name': '截图', 'do': 'shot', 'file': '动画栏_开始做动画.jpg'},
        {'name': '打开对话侧栏', 'do': 'click', 'sel': '#tcChatBtn'},
        {'name': '点对话输入框', 'do': 'click', 'sel': '#tcText'},
        {'name': '说一句让总对话忙着', 'do': 'type', 'text': '慢慢看看素材'},
        {'name': '回车发送', 'do': 'key', 'key': 'Enter', 'code': 'Enter'},
        {'name': '总对话在回复', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('tcStop'))", 'ms': 20000},
        {'name': '总对话忙时“开始做动画”照样能点', 'do': 'wait', 'expr': f"{btn}&&!{btn}.disabled"},
        {'name': '点输入框', 'do': 'click', 'sel': '#tcText'},
        {'name': '再写一句', 'do': 'type', 'text': '先别管素材'},
        {'name': '回车＝排队', 'do': 'key', 'key': 'Enter', 'code': 'Enter'},
        {'name': '排队条上有“现在发”', 'do': 'wait', 'expr': f"{VIS}(document.querySelector('#tcQueue [data-now]'))&&document.getElementById('tcQueue').innerText.includes('先别管素材')"},
        {'name': '“现在发”是看得出能点的实心按钮（正常高度、有底色；2026-12-01 用户：“现在‘发’这 3 个字不太明显”）', 'do': 'wait',
         'expr': "(b=>b.getBoundingClientRect().height>=24&&!['rgba(0, 0, 0, 0)','transparent'].includes(getComputedStyle(b).backgroundColor)&&b.getBoundingClientRect().right<=document.getElementById('tcQueue').getBoundingClientRect().right+1)(document.querySelector('#tcQueue [data-now]'))"},
        {'name': '截图', 'do': 'shot', 'file': '对话栏_排队现在发.jpg'},
        {'name': '点“现在发”', 'do': 'click', 'sel': '#tcQueue [data-now]'},
        {'name': '这句当插话送进去了，排队条空了', 'do': 'wait', 'expr': f"document.getElementById('tcQueue').hidden&&{MSGS}.includes('先别管素材')&&{MSGS}.includes('插话')"},
        {'name': '点“开始做动画”', 'do': 'click', 'sel': '.pane[data-col="动画"] .colstart'},
        {'name': '对话栏切到“做动画”子任务，第一句是固定的话', 'do': 'wait', 'expr': f"document.getElementById('tcScope').innerText.includes('子任务：做动画')&&{MSGS}.includes('做动画（审片台按钮）')&&!{MSGS}.includes('慢慢看看素材')"},
        {'name': '子任务里 AI 回了话', 'do': 'wait', 'expr': f"[...document.querySelectorAll('#tcMsgs .ai')].some(x=>!x.querySelector('.caret')&&x.querySelector('.txt'))", 'ms': 30000},
        {'name': '截图', 'do': 'shot', 'file': '对话栏_子任务做动画.jpg'},
        {'name': '点“← 总对话”', 'do': 'click', 'sel': '#tcScope [data-back]'},
        {'name': '总对话原样（刚才的话都在），多一张“做动画”卡片和一句结果', 'do': 'wait', 'expr': f"{MSGS}.includes('慢慢看看素材')&&[...document.querySelectorAll('#tcMsgs .tcard')].some(x=>x.innerText.includes('做动画'))&&{MSGS}.includes('子任务「做动画」')"},
        {'name': '截图', 'do': 'shot', 'file': '对话栏_总对话里的子任务卡片.jpg'},
        {'name': '点“停止”（总对话）', 'do': 'click', 'sel': '#tcStop'},
        {'name': '顶部出现“以前的对话”按钮', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('tcHist'))", 'ms': 20000},
        {'name': '点“以前的对话”', 'do': 'click', 'sel': '#tcHist'},
        {'name': '列出做完的子任务', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('tcArch'))&&document.getElementById('tcArch').innerText.includes('子任务：做动画')"},
        {'name': '点那一段', 'do': 'click', 'sel': '#tcArch [data-arch]'},
        {'name': '只读翻看：看得到子任务的话', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('tcBack'))&&{MSGS}.includes('做动画（审片台按钮）')"},
        {'name': '点“回到现在的对话”', 'do': 'click', 'sel': '#tcBack'},
        {'name': '回到总对话', 'do': 'wait', 'expr': f"{MSGS}.includes('慢慢看看素材')"},
        {'name': '切到封面栏', 'do': 'js', 'code': "(location.hash='#封面',true)"},
        {'name': '封面栏中间有“开始做封面”', 'do': 'wait', 'expr': f"{VIS}(document.querySelector('.pane[data-col=\"封面\"] .colstart'))&&document.querySelector('.pane[data-col=\"封面\"] .colstart').textContent==='开始做封面'"},
        {'name': '截图', 'do': 'shot', 'file': '封面栏_开始做封面.jpg'},
    ]


def home_steps(base):
    return [
        {'name': '打开首页', 'do': 'open', 'url': base + '/'},
        {'name': '首页列出已有项目', 'do': 'wait', 'expr': "document.body.innerText.includes('旧的标题')||document.body.innerText.includes('P1')"},
        {'name': '切到列表', 'do': 'click', 'sel': '#v-list'},
        {'name': '列表里也有这个项目', 'do': 'wait', 'expr': "document.getElementById('v-list').getAttribute('aria-pressed')==='true'&&(document.body.innerText.includes('旧的标题')||document.body.innerText.includes('P1'))"},
        {'name': '切回看板', 'do': 'click', 'sel': '#v-board'},
        {'name': '点“新建项目”', 'do': 'click', 'sel': '#newbtn'},
        {'name': '点题目输入框', 'do': 'click', 'sel': '#newtitle'},
        {'name': '写题目', 'do': 'type', 'text': '端到端检查新建的'},
        {'name': '点“建立并开始撰稿”', 'do': 'click', 'sel': '#newgo'},
        {'name': '新建后进了这个项目的文稿栏', 'do': 'wait', 'expr': f"decodeURIComponent(location.hash)==='#写稿'&&{VIS}(document.getElementById('wbody'))", 'ms': 40000},
        {'name': '贴进一大段带“## 标题”的字', 'do': 'js', 'code': f"(()=>{{const el=document.getElementById('wbody');el.focus();const dt=new DataTransfer();dt.setData('text/plain','{PASTE}');el.dispatchEvent(new ClipboardEvent('paste',{{clipboardData:dt,bubbles:true,cancelable:true}}));return true}})()"},
        {'name': '贴稿自动分出标题和正文', 'do': 'wait', 'expr': "document.getElementById('wtitle').value==='装修细节为什么做不到位'&&document.getElementById('wbody').innerText.includes('第二段说灯光')"},
        {'name': '点“版本”', 'do': 'click', 'sel': '.pane[data-col=写稿] .colhead button, .pane[data-col=写稿] .colhead summary', 'text': '版本'},
        {'name': '版本浮层打开，叫“文稿的版本”', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('wverBody'))&&document.getElementById('wverBody').innerText.includes('文稿的版本')"},
        {'name': '按 Esc', 'do': 'key', 'key': 'Escape', 'code': 'Escape'},
        {'name': 'Esc 关掉版本浮层', 'do': 'wait', 'expr': f"!{VIS}(document.getElementById('wverBody'))"},
        {'name': '截图', 'do': 'shot', 'file': '首页_新建后进文稿栏.jpg'},
    ]


def main(argv):
    shots = Path(argv[argv.index('--shots') + 1]).resolve() if '--shots' in argv else None
    if not node(): print('跳过 界面端到端检查：没装 node（装了 Node.js 再跑）'); return 0
    tmp = Path(tempfile.mkdtemp()).resolve(); env0 = dict(os.environ)
    if not os.environ.get('THINKCUT_PROFILES'):      # 用测试自己的配置档（“测试IP”当默认 IP），不靠这台 Mac 上哪个真 IP 的配置；和各块 run_tests.sh 一样
        os.environ['THINKCUT_PROFILES'] = subprocess.run([sys.executable, str(ROOT / 'bin' / 'make_test_profile.py'), str(tmp / '配置档')], capture_output=True, text=True, check=True).stdout.strip()
    from thinkcut import workbench as W, home as HM, engine as E          # noqa: E402
    from thinkcut import test_chat as TC                                  # noqa: E402
    from thinkcut.test_board import project                               # noqa: E402
    from thinkcut.test_home import free_ports                             # noqa: E402
    from thinkcut.common import rj, wj                                    # noqa: E402
    fails = []; srvs = []; made = []

    def check(ok, msg, more=''):
        print(('通过 ' if ok else '失败 ') + msg + ('' if ok or not more else '：' + more), flush=True)
        if not ok: fails.append(msg)

    def run(title, steps):
        rows, code, err = drive(steps, shots)
        if code == 3: return None, err
        for r in rows: check(r['ok'], f"{title}｜{r['name']}", r.get('error', ''))
        missing = len(steps) - len(rows)
        if missing > 0: check(False, f'{title}｜后面 {missing} 步没跑到', err[-300:])
        return rows, err

    try:
        prog = tmp / '程序'; (prog / 'projects' / 'bin').mkdir(parents=True); (prog / 'projects/bin/project.py').write_text(TC.FAKE_PROJECT, encoding='utf-8')
        os.environ.update(THINKCUT_AI_PATH=str(TC.fake_bin(tmp / 'bin')), THINKCUT_AI_SETTINGS=str(tmp / 'AI引擎设置.json'), FAKE_AI_LOG=str(tmp / 'fake.log'), FAKE_LOGGED='1',
                          FAKE_PROBE=str(tmp / 'probe.json'), THINKCUT_HOME_CHAT=str(tmp / '首页对话'), THINKCUT_BROKER_PROGRAM=str(prog), THINKCUT_BROKER_TAKE='10',
                          THINKCUT_RESOLVE_LOCK=str(tmp / 'resolve.lock'))
        E._cache.clear(); root = tmp / '片子'; root.mkdir(); (root / 'finish').mkdir()
        pd, job, _ = project(root); dv = FakeDV(W)
        srv = W.make_server(job, 0, dv); srvs.append(srv); threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{srv.server_address[1]}'

        pics = pd / '02_制作' / '样张'; pics.mkdir(parents=True, exist_ok=True)        # AI 回复里提到的样张（文件夹里还有一个不是图片的，不该显示）
        for n in ('A_深海蓝', 'B_标题蓝', 'C_实黑'): (pics / f'{n}.png').write_bytes(TC.tiny_png())
        (pics / '说明.txt').write_text('不是图片', encoding='utf-8')
        rows, err = run('审片台', bench_steps(base, pics))
        if rows is None:
            print('跳过 界面端到端检查：' + (err or '无头 Chrome 起不来')); return 0
        check(dv.switched == 1, '审片台｜“切到审核线”只切了一次（页面点的那一下）', f'切了 {dv.switched} 次')
        check(dv.plays == 2, '审片台｜开错时那一下没播；切对以后点播放、按空格各播一次', f'达芬奇收到 {dv.plays} 次播放')
        check(len(dv.gotos) >= 1, '审片台｜点全文里的字，达芬奇跳过去', f'跳转 {dv.gotos}')
        check(any(abs(g - 12.3) < 0.01 for g in dv.gotos), '审片台｜点事项卡上的“▶ 达芬奇 0:12.3”，达芬奇真的跳了', f'跳转 {dv.gotos}')

        with contextlib.suppress(Exception): srv.chat.stop()
        cfg = rj(job.dir / 'job.json'); old = cfg.pop('review_timeline'); cfg['main_timeline'] = 'v2_主线'; wj(job.dir / 'job.json', cfg)      # 换了口播：没有审核线名，以前建过
        wj(job.dir / '快照' / f'{old}_建好时.json', {}); shutil.rmtree(job.dir / '导航', ignore_errors=True)
        t0 = time.time()
        while (srv.chat.busy() or srv.runner.busy()) and time.time() - t0 < 30: time.sleep(0.2)      # 文稿栏提交 AI 的那一批（替身做 8 秒）也做完
        run('换口播以后', rebuild_steps(base))
        t0 = time.time()
        while srv.chat.busy() and time.time() - t0 < 30: time.sleep(0.2)
        run('栏目开始按钮', colstart_steps(base))
        check(not (job.dir / '审片工作台' / '对话存档').exists() and any(t['kind'] == '动画' for t in srv.tasks.cards()), '栏目开始按钮｜点了“开始做动画”：开的是子任务，总对话没存档')

        ports = free_ports(4); hs = HM.make_server(root, 0, ports); srvs.append(hs); threading.Thread(target=hs.serve_forever, daemon=True).start()
        run('首页', home_steps(f'http://127.0.0.1:{hs.server_address[1]}'))
        made = [d for d in root.iterdir() if d.is_dir() and '端到端检查新建的' in d.name]
        check(len(made) == 1 and (made[0] / '项目.json').is_file(), '首页｜新建项目真的建出了项目文件夹', str([d.name for d in root.iterdir()]))
    finally:
        for d in made:
            with contextlib.suppress(Exception), contextlib.redirect_stdout(io.StringIO()): W.stop(W.open_film(d))      # 首页新建时起的审片台（真的后台进程）
        for s in srvs:
            with contextlib.suppress(Exception): s.tasks.stop_all()
            for x in (getattr(s, 'chat', None), getattr(s, 'runner', None)):
                with contextlib.suppress(Exception): x and x.stop()
            with contextlib.suppress(Exception): s.shutdown(); s.server_close()
        os.environ.clear(); os.environ.update(env0); shutil.rmtree(tmp, ignore_errors=True)
    print(f'界面端到端检查：{"全部通过" if not fails else f"{len(fails)} 项没过"}' + (f'；截图在 {shots}' if shots else ''))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
