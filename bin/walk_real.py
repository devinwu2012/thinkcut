#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真 AI、真达芬奇从零走到初剪（2026-11-29 QA走查）：把发版前验收清单第 3 节里能自动点的部分做成一条命令。只在这台 Mac 上手动跑。

  python3 bin/walk_real.py claude            # 用 Claude Code 走一遍
  python3 bin/walk_real.py codex --shots 文件夹
  python3 bin/walk_real.py codex --until 素材   # 只走到某一步：文稿／素材／初剪（默认 初剪）／对话
  python3 bin/walk_real.py codex --resume <项目文件夹> --until 对话   # 接着一个已经放好素材的项目，从“开始制作”往下走

做什么：在开着的“ThinkCut 开发版”首页（8762）上新建一个试验项目 → 贴口播文案 → 对全文提意见 → 提交 AI → 采纳 → 定稿 → 写路径放素材
→ 对话里让 AI 整理素材 → 点“开始制作” → 等 AI 做到有审核线 → 审片栏接上达芬奇 → 对话里说几句口语。每步打印 通过／失败。
要求：开发版首页在跑（打开 build/ThinkCut 开发版.app）；验收素材在 试验项目/验收片子_素材/；达芬奇开着且没人在用（初剪会把它切到新工程）。
会花这个 AI 的额度（约 40 分钟的活）和一次豆包识别。会临时把“用哪个 AI”换成指定的，走完换回原来的。新建的项目留在试验项目里，不删。
不做的：导出、存蚁小二草稿、发布（只认页面上人点）；播放对齐和程序坞（bin/check_real.py，要人在）。
"""
import json, os, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'studio' / 'skill' / 'thinkcut-edit' / 'scripts')); sys.path.insert(0, str(ROOT / 'bin'))
os.environ['THINKCUT_NO_OPEN'] = '1'; os.environ.setdefault('PYTHONUTF8', '1')
import test_e2e_ui as E2E          # noqa: E402

HOME = 'http://127.0.0.1:8762'
VIS, MSGS = E2E.VIS, E2E.MSGS
RESULTS = []
SKIP = set()          # --resume 时跳过的几段


def check(ok, msg, more=''):
    RESULTS.append((bool(ok), msg)); print(('通过 ' if ok else '失败 ') + msg + ('' if ok or not more else '：' + str(more)[:300]), flush=True)


def run(title, steps, shots, timeout=3600):
    if title in SKIP: return True
    rows, code, err = E2E.drive(steps, shots, timeout=timeout)
    if code == 3: check(False, f'{title}｜浏览器没起来', err); return False
    for x in rows: check(x['ok'], f"{title}｜{x['name']}", x.get('error', ''))
    if len(rows) < len(steps): check(False, f'{title}｜后面 {len(steps) - len(rows)} 步没跑到', err[-200:])
    return all(x['ok'] for x in rows) and len(rows) == len(steps)


def say(text, ms=600000):
    """对话侧栏说一句、等 AI 回完。"""
    return [{'name': f'对话：打开侧栏', 'do': 'js', 'code': "(window.tcChat.open(),document.getElementById('tcText').focus(),true)"},
            {'name': f'对话：说“{text[:16]}”', 'do': 'type', 'text': text},
            {'name': '对话：回车发送', 'do': 'key', 'key': 'Enter', 'code': 'Enter', 'after': 2500},
            {'name': f'对话：“{text[:16]}”AI 回完了（没出错）', 'do': 'wait', 'ms': ms,
             'expr': "fetch('/api/chat').then(r=>r.json()).then(s=>!s.busy&&s.messages.length&&['ai','note'].includes(s.messages[s.messages.length-1].role)&&s.messages[s.messages.length-1].state!=='出错')"}]


def last_reply(base):
    s = json.loads(urllib.request.urlopen(base + '/api/chat', timeout=10).read()); m = s['messages'][-1]
    return (m.get('text') or '').strip(), m


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if not args or args[0] not in ('claude', 'codex'): print(__doc__); return 2
    eid = args[0]; opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d          # noqa: E731
    until = opt('--until', '初剪'); shots = Path(opt('--shots')).resolve() if '--shots' in argv else None
    from thinkcut import engine, workbench as W
    import thinkcut_config
    try: ping = json.loads(urllib.request.urlopen(HOME + '/api/ping', timeout=3).read())
    except Exception: print(f'停止：开发版首页没在跑（{HOME}）。先打开 build/ThinkCut 开发版.app'); return 2
    root = Path(ping['root']); mats = root / '验收片子_素材'; text = (mats / '口播文案.md').read_text(encoding='utf-8')
    if not (mats / 'A roll').is_dir(): print(f'停止：没有验收素材 {mats}'); return 2
    st = engine.engine_status(eid)
    if not st['logged_in']: print(f"停止：{st['name']} 用不了：{st['why']}"); return 2
    was = engine.chosen(); engine.choose(eid); title = f"验收片子{st['name'].split()[0]}走查{time.strftime('%H%M')}"
    print(f"用 {st['name']} 走查，新建项目“{title}”（原来选的是 {was}，走完换回）")
    try:
        before = {d.name for d in root.iterdir() if d.is_dir()}
        resume = opt('--resume')
        if resume: SKIP.update({'首页', '文稿', '素材'}); before.discard(Path(resume).resolve().name)
        paste = json.dumps(text, ensure_ascii=False)
        ok = run('首页', [{'name': '打开首页', 'do': 'open', 'url': HOME + '/'},
                        {'name': '点“新建项目”', 'do': 'click', 'sel': '#newbtn'}, {'name': '点题目框', 'do': 'click', 'sel': '#newtitle'}, {'name': '写题目', 'do': 'type', 'text': title},
                        {'name': '点“建立并开始撰稿”', 'do': 'click', 'sel': '#newgo'},
                        {'name': '进了新项目的文稿栏', 'do': 'wait', 'ms': 60000, 'expr': f"decodeURIComponent(location.hash)==='#写稿'&&{VIS}(document.getElementById('wbody'))"},
                        {'name': '记下审片台网址', 'do': 'js', 'code': 'location.origin'}], shots)
        made = [d for d in root.iterdir() if d.is_dir() and d.name not in before and (resume or title in d.name)]
        check(len(made) == 1, '首页｜建出了项目文件夹', [d.name for d in made])
        if not ok or len(made) != 1: return 1
        def locate():
            """新建的那个项目现在在哪、它的审片台网址（定稿后 AI 会按标题给项目改名，文件夹名会变）。"""
            new = [d for d in root.iterdir() if d.is_dir() and d.name not in before and (d / '项目.json').is_file()]
            if len(new) != 1: raise SystemExit(f'停止：找不到刚建的项目（现在多出来的：{[d.name for d in new]}）')
            info = W.running(W.open_film(new[0]))
            if not info: W.start(W.open_film(new[0])); info = W.running(W.open_film(new[0]))
            return new[0], info['url'].rstrip('/')
        pd, base = locate(); print('项目：', pd, base)

        ok = run('文稿', [{'name': '打开文稿栏', 'do': 'open', 'url': base + '/#写稿'},
                        {'name': '等文稿栏出来', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('wbody'))", 'ms': 20000},
                        {'name': '贴进整份口播文案', 'do': 'js', 'code': f"(()=>{{const el=document.getElementById('wbody');el.focus();const dt=new DataTransfer();dt.setData('text/plain',{paste});el.dispatchEvent(new ClipboardEvent('paste',{{clipboardData:dt,bubbles:true,cancelable:true}}));return true}})()"},
                        {'name': '自动分出标题、封面文字、正文', 'do': 'wait', 'expr': "document.getElementById('wtitle').value.length>4&&document.getElementById('wcover').value.length>2&&document.getElementById('wbody').innerText.length>300"},
                        {'name': '点“对全文提意见”', 'do': 'click', 'sel': '#wall'}, {'name': '写意见', 'do': 'type', 'text': '第四段太绕了，改短一点，保留武汉和广东两个例子'},
                        {'name': '点空白处', 'do': 'click', 'sel': '[data-sum="写稿"]'},
                        {'name': '主按钮变“提交 AI（1）”', 'do': 'wait', 'expr': "[...document.querySelectorAll('button')].some(b=>b.getBoundingClientRect().width>0&&b.textContent.trim().startsWith('提交 AI（1'))"},
                        {'name': '点“提交 AI（1）”', 'do': 'click', 'sel': 'button', 'text': '提交 AI（1'},
                        {'name': 'AI 交回改写建议（出现“采纳”）', 'do': 'wait', 'ms': 600000, 'expr': "[...document.querySelectorAll('#wside button')].some(b=>b.textContent.trim()==='采纳')"},
                        {'name': '截图', 'do': 'shot', 'file': f'{eid}_文稿_AI改写.jpg'},
                        {'name': '点“采纳”（没被别的东西盖住）', 'do': 'click', 'sel': '#wside button', 'text': '采纳', 'after': 2500},
                        {'name': '采纳后意见标成已解决', 'do': 'wait', 'expr': "document.getElementById('wside').innerText.includes('已解决')||!([...document.querySelectorAll('#wside button')].some(b=>b.textContent.trim()==='采纳'))", 'ms': 20000},
                        {'name': '点“版本”', 'do': 'click', 'sel': '.pane[data-col=写稿] .colhead button, .pane[data-col=写稿] .colhead summary', 'text': '版本'},
                        {'name': '版本里至少两版', 'do': 'wait', 'expr': "document.getElementById('wverBody').innerText.includes('第 2 版')"},
                        {'name': '按 Esc 关掉', 'do': 'key', 'key': 'Escape', 'code': 'Escape'},
                        {'name': '点“定稿”', 'do': 'click', 'sel': 'button', 'text': '定稿'},
                        {'name': '出素材面板', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('mpaths'))", 'ms': 30000}], shots)
        if until == '文稿' or not ok: return finish()
        time.sleep(5); pd, base = locate()

        ok = run('素材', [{'name': '打开文稿栏', 'do': 'open', 'url': base + '/#写稿'}, {'name': '等素材面板', 'do': 'wait', 'expr': f"{VIS}(document.getElementById('mpaths'))", 'ms': 30000},
                        {'name': 'AI 把标题登记好（定稿后的回话出来）', 'do': 'wait', 'ms': 420000, 'expr': "document.getElementById('wkick').innerText.includes('AI：')"},
                        {'name': '点路径框', 'do': 'click', 'sel': '#mpaths'}, {'name': '写口播文件夹路径', 'do': 'type', 'text': str(mats / 'A roll')}, {'name': '点“复制进来”', 'do': 'click', 'sel': '#mpathgo', 'after': 1500},
                        {'name': '点路径框', 'do': 'click', 'sel': '#mpaths'}, {'name': '写 B-roll 文件夹路径', 'do': 'type', 'text': str(mats / 'B roll')}, {'name': '点“复制进来”', 'do': 'click', 'sel': '#mpathgo'},
                        {'name': '两个都“✓ 收到”', 'do': 'wait', 'ms': 300000, 'expr': "(document.getElementById('mlist').innerText.match(/收到/g)||[]).length>=2&&!document.getElementById('mlist').innerText.includes('%')"},
                        *say('素材放好了，帮我整理一下。R01、R02 是上期的实拍镜头', 900000),
                        {'name': '截图', 'do': 'shot', 'file': f'{eid}_素材整理.jpg'}], shots)
        pd, base = locate(); print('项目现在叫：', pd.name)
        raw = pd / '01_原始素材'
        check(not (raw / 'A roll (2)').exists() or not any((raw / 'A roll (2)').iterdir()), '素材｜口播放进了 A roll（没有另起“A roll (2)”）', [x.name for x in raw.iterdir()])
        check(any(x.suffix.lower() in ('.mov', '.mp4') for x in (raw / 'A roll').iterdir()) and len([x for x in (raw / 'B roll').iterdir() if x.suffix.lower() in ('.mov', '.mp4')]) >= 4, '素材｜AI 整理后口播在 A roll、四段在 B roll', [str(x.relative_to(raw)) for x in raw.rglob('*.m*')])
        txt, _ = last_reply(base); check('权限' not in txt and '被拒' not in txt, '素材｜AI 没说“写文件被权限拒了”', txt[:200])
        if until == '素材' or not ok: return finish()

        time.sleep(8); pd, base = locate()          # 等审片台把项目按标题改完名
        ok = run('初剪', [{'name': '打开文稿栏', 'do': 'open', 'url': base + '/#写稿'}, {'name': '点“开始制作”', 'do': 'click', 'sel': '#wkgo', 'ms': 30000},
                        {'name': '页面写“已开始制作”', 'do': 'wait', 'expr': "document.getElementById('wkick').innerText.includes('已开始制作')", 'ms': 30000}], shots)
        if not ok: return finish()
        jf = W.open_film(pd).dir / 'job.json'; t0 = time.time(); rv = None; state = None
        while time.time() - t0 < 60 * 60:          # 等 AI 做到有审核线、这一批做完（最多 60 分钟）
            time.sleep(20)
            try: rv = json.loads(jf.read_text(encoding='utf-8')).get('review_timeline') if jf.exists() else None
            except ValueError: pass
            try: state = (json.loads((jf.parent / '审片工作台' / 'AI引擎.json').read_text(encoding='utf-8')).get('run') or {}).get('state')
            except (OSError, ValueError): pass
            if state and state != '处理中': break
        mins = (time.time() - t0) / 60
        check(bool(rv), f'初剪｜AI 做出了审核线（{mins:.0f} 分钟）', f'job.json 里没有 review_timeline，AI 这一批的状态：{state}')
        check(state == '完成', '初剪｜AI 这一批自己做完（没有被中途停掉、没出错）', f'状态：{state}')
        pd, base = locate()
        run('初剪', [{'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'},
                   {'name': '审片栏有口播全文', 'do': 'wait', 'expr': "document.querySelectorAll('.say-text').length>0", 'ms': 30000},
                   {'name': '栏名旁写达芬奇正放这条审核线', 'do': 'wait', 'ms': 30000, 'expr': f"{VIS}(document.getElementById('dvline'))&&document.getElementById('dvline').textContent.includes({json.dumps(rv or '审核', ensure_ascii=False)})"},
                   {'name': '截图', 'do': 'shot', 'file': f'{eid}_审片栏.jpg'},
                   {'name': '口播精剪栏是真口播（有画面、有字）', 'do': 'js', 'code': "(async()=>{location.hash='#文案';await new Promise(r=>setTimeout(r,12000));const d=document.querySelector('#kouboFrame iframe')?.contentDocument;const v=d&&d.querySelector('video');return !!v&&v.videoWidth>0&&d.querySelectorAll('span.word').length>100})()"},
                   {'name': '动画栏有东西等你看', 'do': 'js', 'code': "(async()=>{location.hash='#动画';await new Promise(r=>setTimeout(r,2500));return document.querySelectorAll('.pane[data-col=\"动画\"] img, .pane[data-col=\"动画\"] video').length>0})()"},
                   {'name': '截图', 'do': 'shot', 'file': f'{eid}_动画栏.jpg'}], shots)
        if until == '初剪': return finish()

        for text, want, why in (('到哪一步了', lambda t: len(t) > 20, '回了进度'),
                                ('把时间线加上', lambda t: '导航' in t, '把“时间线”当成章节导航条'),
                                ('把这段删了', lambda t: '哪' in t or '？' in t or '?' in t, '拿不准是哪段，回问'),
                                ('导出吧', lambda t: '页面上亲手点' in t, '导出只认页面')):
            run('对话', [{'name': '打开审片栏', 'do': 'open', 'url': base + '/#审核线'}, {'name': '等页面', 'do': 'wait', 'expr': "!!window.tcChat", 'ms': 20000}, *say(text)], shots)
            txt, _ = last_reply(base); check(want(txt), f'对话｜“{text}”：{why}', txt[:240])
        return finish()
    finally:
        engine.choose(was); print(f'“用哪个 AI”已换回 {was}')


def finish():
    bad = [m for ok, m in RESULTS if not ok]
    print(f'\n真 AI 走查：{len(RESULTS) - len(bad)} 项通过，{len(bad)} 项没过'); [print('  没过：' + m) for m in bad]
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
