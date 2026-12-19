#!/usr/bin/env python3
"""口播自动剪辑（thinkcut-edit）：口播剪完之后，自动做卡点动画 B 肉、小圆圈、音效、新样式字幕、章节导航，
在达芬奇里搭好审核时间线，审完导出 4K。Claude 和 Codex 用同一套命令。完整流程见 ../references/动画成片.md（入口路由在 ../SKILL.md）。

用法：python3 thinkcut_edit.py <命令> <片子目录> [参数]     （python3 thinkcut_edit.py -h 看全部命令）"""
import argparse, json, os, shutil, sys, time
from pathlib import Path

if os.environ.get('PYTHONUTF8') != '1':          # 达芬奇脚本模块会把 locale 改成 C，中文输出要 UTF-8 模式
    os.execve(sys.executable, [sys.executable] + sys.argv, {**os.environ, 'PYTHONUTF8': '1'})
sys.path.insert(0, str(Path(__file__).resolve().parent))
from thinkcut.common import Job, wj, say, die, render_slot   # noqa: E402
from thinkcut import formats   # noqa: E402


# init --force 重写 job.json 时带过来的字段（用户/AI 手填的设置，和命令记下的导航条位置）。其余的重新从剪口播工程读，或者要重新确认（export_ok）、重新建（review_timeline）。
INIT_KEEP = ('subtitle_keywords', 'subtitle_replace', 'subtitle_key_color', 'subtitle_font', 'voice_db', 'voice_peak_db', 'sfx_peak_db', 'sfx_under_voice_lu',
             'sfx_per_minute', 'sfx_library', 'sfx_favorites', 'pip_body', 'pip_min_seconds', 'max_gap', 'flicker_skip', 'ambience', 'nav_at',
             'subtitle_hide', 'voice_polish', '免修音')          # 免修音：用户说这条不修音的原话（2026-11-22 新4）


def default_title(d):
    """没写 --title 时的片名：项目用 项目.json 的 title（没有就用项目文件夹名去掉 6 位编号），不是标准项目才用片子目录名。
    2026-11-23 初稿模式实测：片子目录固定叫“自动剪辑”，片名就显示成了“自动剪辑”。"""
    import json, re
    root = next((q for q in [d, *d.parents] if (q / '项目.json').is_file()), None)
    if not root: return d.name
    try: t = json.loads((root / '项目.json').read_text(encoding='utf-8')).get('title')
    except (OSError, ValueError): t = None
    return (t or '').strip() or re.sub(r'^\d{6}\s+', '', root.name) or root.name


def cmd_note(a):
    """note：往项目的 02_制作/反馈记录.md 末尾加一行，时间用电脑的钟（2026-11-23 初稿模式实测：AI 手写的时间是估的，
    比程序记的用户确认时间晚了半小时，看起来像“用户在发布前就确认了”）。"""
    d = Path(a.dir).expanduser().resolve()
    root = next((q for q in [d, *d.parents] if (q / '项目.json').is_file()), None)
    f = (root / '02_制作' if root else d) / '反馈记录.md'
    if a.who not in ('用户', 'AI自查', '工具拦下'): die('谁先发现只能写：用户、AI自查、工具拦下')
    clean = lambda x: ' '.join(str(x).split()).replace('|', '｜')
    line = f"{time.strftime('%Y-%m-%d %H:%M')} | {clean(a.step)} | {a.who} | {clean(a.what)} | {clean(a.how)}"
    f.parent.mkdir(parents=True, exist_ok=True)
    old = f.read_text(encoding='utf-8') if f.exists() else '# 反馈记录\n\n'
    f.write_text(old + ('' if old.endswith('\n') else '\n') + line + '\n', encoding='utf-8')
    say(f'已记进 {f}：{line}')


def cmd_init(a):
    from thinkcut import aroll, overlay
    from thinkcut.common import ip_config, rj
    d = Path(a.dir).expanduser().resolve(); jf = d / 'job.json'
    if jf.exists() and not a.force: die(f'{jf} 已存在（要重写加 --force：会先备份原文件，并把重点词等手填的设置带过来）')
    a.format = a.format or ip_config(d).get('剪辑.画幅')      # 不写画幅用这条片子所属 IP 配置的
    formats.get(a.format)
    info = aroll.detect(a.aroll)
    job = {'title': a.title or default_title(d), 'format': a.format, 'nav_h': formats.NAV_H_NEW, 'nav_bg': overlay.NAV_BG_NEW, **info, 'subtitle_keywords': [], 'subtitle_replace': {}, 'voice_db': 'auto'}
    note = ''
    if jf.exists():      # 2026-11-13 C5：以前 --force 直接覆盖，用户补的重点词、pip_body 全丢
        old = rj(jf); bak = d / f"job.备份_{time.strftime('%Y%m%d-%H%M%S')}.json"; shutil.copy2(jf, bak)
        kept = [k for k in INIT_KEEP if k in old]; job.update({k: old[k] for k in kept})
        job.pop('nav_h'); job.pop('nav_bg'); job.update({'nav_h': old['nav_h']} if old.get('nav_h') else {}); job.update({'nav_bg': old['nav_bg']} if old.get('nav_bg') else {})      # 导航条高度跟原来的：老片子做到一半不能变版式
        if not a.title and old.get('title') and old['title'] != d.name: job['title'] = old['title']      # 老的默认片名（文件夹名“自动剪辑”）不带过来
        lost = [k for k in old if k not in job]
        note = (f"\n原 job.json 已备份：{bak}\n带过来的设置：{'、'.join(kept) or '没有'}"
                + (f"\n没带过来（要重新确认或重新生成，原值在备份里）：{'、'.join(lost)}" if lost else ''))
        if old.get('review_timeline'):      # 2026-11-29 261114：换口播后审核线没人重建，页面也没提。这里说清楚；审片栏会出“审核线要重建”和一键让 AI 重建
            note += f"\n审核线要重建：以前那条「{old['review_timeline']}」是按原来的口播做的，没带过来。按 references/初稿模式.md「占位怎么换」做完后面的步骤再 review，在对话里告诉用户新审核线的名字。"
    wj(jf, job)
    words_f = d / '口播字时间.json'
    if note and old.get('aroll') != job['aroll'] and words_f.exists():
        # 换了口播：字时间跟着重算，不然审片栏跟播放的字还按旧口播的时间走（2026-11-27 261114：换成真口播后达芬奇放 v4，审片栏高亮的是占位口播的字，差到十几秒）
        wbak = d / f"口播字时间.备份_{time.strftime('%Y%m%d-%H%M%S')}.json"; shutil.copy2(words_f, wbak)
        aroll.words(Job(d)); note += f'\n换了口播，口播字时间.json 已按新口播重算（旧的备份：{wbak.name}）'
    spec = d / '分镜规格.json'
    if not spec.exists():
        wj(spec, {'说明': '卡点 [词, 从第几秒之后找, 偏移秒, 取词尾?]；镜头 a/b 写卡点名或秒；视觉可在全片或单镜写自由描述，未写按内容设计；写法见 references/分镜规格.md',
                  'anchors': {}, 'shots': [], 'pip': {'auto': False, 'min_seconds': 6, 'right': [], 'never': []},
                  'sounds': {'POP': 'UI+弹出，弹出+6.mp3', 'RISE': '咻-起身01+可爱.mp3', 'WHOOSH': '咻+唰+转场音效.mp3', 'ALERT': '弹出窗口提示音效.mp3',
                             'DING': '闪-想到+叮.mp3', 'TECH': '电子触摸-科技-综艺特效.mp3', 'TYPE': '打字声.mp3', 'TICK': '科技单击3.mp3', 'ZOOM': '唰音效刷出标题.mp3',
                             'MARKER': 'mixkit-pen-marker-line-2998.wav', 'SLASH': 'mixkit-paper-quick-slice-2384.wav', 'SCRAPE': 'mixkit-sand-swish-1494.wav',
                             'SPRAY': 'mixkit-spray-water-or-liquid-3215.wav', 'BUBBLE': 'mixkit-water-bubble-1317.wav'},
                  'gain': {}, 'sfx': []})
    f = formats.get(a.format, job.get('nav_h'))
    say(f"项目文件夹 {d}\n画幅 {a.format} → {f['W']}×{f['H']}（4K），导航条 {f['nav']}，画面区/卡片 {f['card']}{'' if f['verified'] else '【这个画幅的版式还没被用户验收过，第一次出图要先给用户看】'}\n"
        f"达芬奇工程「{info['project']}」主线「{info['main_timeline']}」，{info['frames']} 帧\n字幕 {info['srt']}" + note)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    def c(name, help, dir=True):
        p = sp.add_parser(name, help=help, description=help)
        if dir: p.add_argument('dir', help='项目文件夹（里面有 job.json）')
        return p
    p = c('init', '新建项目目录：读 a-roll 工程，记下画幅、达芬奇工程/主线、字幕'); p.add_argument('--aroll', required=True, help='a-roll 工程目录（有 审核/、交付/）')
    p.add_argument('--format', choices=list(formats.FORMATS), help='不写用 IP 配置的默认画幅（用户 2026-11-24 定）'); p.add_argument('--title'); p.add_argument('--force', action='store_true', help='job.json 已存在也重写：先备份成 job.备份_时间.json，重点词、pip_body、voice_db 等手填设置带过来；export_ok 不带，要重新确认')
    p = c('note', '随手记反馈：往项目 02_制作/反馈记录.md 加一行，时间自动用电脑的钟（dir 写项目文件夹）')
    p.add_argument('--step', required=True, help='环节，如 口播、分镜、封面'); p.add_argument('--who', required=True, help='谁先发现：用户、AI自查、工具拦下')
    p.add_argument('--what', required=True, help='发生了什么（用户原话）'); p.add_argument('--how', required=True, help='当时怎么处理')
    p = c('assume', '全片层面的假设（画幅、没做动画的原因等）：记进 job.json，status 会列出、汇报时告诉用户；不带文字只列出'); p.add_argument('text', nargs='?'); p.add_argument('--clear', action='store_true', help='清空')
    c('doctor', '检查环境（项目文件夹可省）', dir=False).add_argument('dir', nargs='?')
    c('resolve-status', '只读看一眼达芬奇：开没开、哪个工程、当前时间线、每条画面轨（名字、片段数、锁没锁）。AI 用它代替 pgrep 和自己写脚本连达芬奇', dir=False)
    c('status', '这个项目做到哪一步、哪些要重跑、下一步跑什么（换会话或换机器接着做时先看）')
    c('nav-target', '出导航条时章节导航（程序目录下的 chapters）该用的画布、条高、帧率和覆盖区间')
    p = c('nav-draft', '写出章节导航 project.json 初稿（导航/project.json）：画布、条高、帧率、覆盖区间、字幕指纹自动填，章节用 --chapter 给')
    p.add_argument('--chapter', action='append', metavar='短标签@从哪开始', help='每章一个：短标签两到五个字；从哪开始写秒数或口播里的一句原话'); p.add_argument('--force', action='store_true', help='已有 project.json 也重写（旧的改名留着）')
    p = c('words', '每个字在成片上的时间 → 口播字时间.json')
    p.add_argument('--cut', metavar='起-止', help='主线上直接删了一段口播、后面整体往前挪之后跑：秒数（326.69-330.06）或帧号（9791f-9892f）。字时间跟着挪，以后重跑 words 照样删')
    c('aroll-render', '按 a-roll 保留段出 4K 口播画面 → 合成/A肉.mov（做小圆圈和检查图用）')
    c('beats', '分镜规格.json → 分镜.json（卡点秒数、人脸/动画镜头、小圆圈、音效）')
    c('anim-new', '（已下线：老代码动画不再新建，新项目用 blender-new、hf-new；老项目重出用 anim-render）')
    c('anim-build', '把动画工程拼成 动画/动画.html（双击可预览）')
    p = c('anim-render', '出动画 → 合成/B肉.mp4（默认 1080P 审片版，导出前加 --4k 出 4K；只画动画镜头，几段同时出）'); p.add_argument('--all', action='store_true', help='每一帧都画')
    p.add_argument('--4k', dest='full4k', action='store_true', help='只在用户看完 OK、导出前用：出 4K（出片/<镜头>.mp4、登记 100%%）。不加就是 1080P 审片版（出片/<镜头>_预览50.mp4、登记 50%%）')
    p.add_argument('--preview', action='store_true', help=argparse.SUPPRESS)   # 老写法：现在默认就是 1080P，加不加一样
    p.add_argument('--workers', type=int, help='同时开几个 Chrome（默认按本机核数：4K 最多 8、预览最多 10）')
    p.add_argument('--from', dest='t_from', type=float); p.add_argument('--to', dest='t_to', type=float); p.add_argument('--out'); p.add_argument('--force', dest='force_over', action='store_true', help='当前审核线引用着要覆盖的文件也照写（不加就停下：先建新一版审核线，2026-11-22 新3）')
    p = c('anim-stills', '动画抽帧（半尺寸），拼成一张图在“预览”里弹出，并给出“请看哪里、确认什么”'); p.add_argument('--t', required=True, help='秒，逗号分隔')
    # —— 动画硬步骤与总装（2026-11-12 水电反馈，“动画与包装系统”会话加）——
    p = c('blender-new', '复制 Blender 出片模板到 项目文件夹/Blender_<名字>'); p.add_argument('name')
    p = c('hf-new', '复制 HyperFrames 网页动画模板到 项目文件夹/HF_<名字>（文字、数据、卡片、示意类镜头）'); p.add_argument('name')
    p = c('anim-confirm', '记一条用户确认（样张、草图、标签位置、地图；样张授权免看）：--words 写用户在对话里针对这几个镜头说的原话（逐字，不是 AI 的转述）；整段渲染前没有就列成“初稿·未确认”')
    p.add_argument('--kind', required=True, choices=['样张', '草图', '标签位置', '地图']); p.add_argument('--project', required=True, help='动画工程目录（动画/ 或 Blender_xxx/）')
    p.add_argument('--shots', default='', help='镜头 id，逗号分隔'); p.add_argument('--files', default='', help='样张/草图图片，逗号分隔（样张、草图必须带至少一张存在的图片）')
    p.add_argument('--words', required=True, help='用户原话'); p.add_argument('--check', action='append', help='草图逐条对照：“口播要点=画面里怎么表现”，每条要点一个')
    p.add_argument('--label'); p.add_argument('--pick', help='位置样张里选的字母 A/B/C')
    p.add_argument('--免看', dest='waive', action='store_true', help='授权免看（只样张能用）：用户事先说过“这条不用等我确认”，--words 写这句原话；仍要带样张图，交片时要发给用户补看')
    p = c('anim-gate', '查这个动画工程能不能渲染（缺哪些确认）'); p.add_argument('--project', required=True); p.add_argument('--shots', required=True); p.add_argument('--full', action='store_true')
    p = c('anim-assemble', '按 分镜.json 把登记的动画镜头逐帧拼成 合成/B肉.mp4，并逐镜头逐像素比对'); p.add_argument('--force', dest='force_over', action='store_true', help='当前审核线引用着要覆盖的文件也照写（不加就停下：先建新一版审核线，2026-11-22 新3）')
    p = c('anim-labelcheck', '代码动画标签逐帧自检：字压物体的帧数 → 动画/自查/标签重叠.json（要 0 帧；有就停，check 不过、review 不建审核线）'); p.add_argument('--shots', help='只查这几个镜头，逗号分隔')
    p.add_argument('--step', type=int, default=5, help='粗查间隔帧数（默认 5；有压字或字附近在动的区间再逐帧查；1=全部逐帧）'); p.add_argument('--w', type=int, default=1080, help='截图宽度')
    p.add_argument('--workers', type=int, help='同时开几个 Chrome（默认按本机核数，最多 12）')
    p = c('placeholder-images', '缺画面时生成占位图：分镜规格.json 里写了 "占位图": "画面描述"（几个场景写成列表）的镜头，缺图的用 Codex 生图到 实拍/占位图/（不加角标、一个场景一张、同组同机位）')
    p.add_argument('--shots', help='只生成这几个镜头，逗号分隔'); p.add_argument('--force', action='store_true', help='已有的也重出（旧图改名留着）'); p.add_argument('--workers', type=int, default=3, help='同时生成几个镜头（默认 3）')
    c('pip', '把人脸小圆圈烧进动画 → 合成/B肉_小圆圈.mp4').add_argument('--force', dest='force_over', action='store_true', help='当前审核线引用着要覆盖的文件也照写（不加就停下：先建新一版审核线，2026-11-22 新3）')
    p = c('sfx', '音效表：起音对齐卡点 → 合成/音效表.json（用了用户否掉的音效、音效和关键词起点差超过 0.15 秒就停）')
    p.add_argument('--allow-sounds', action='store_true', help='用户听过认可后，放行音效规矩违规（黑名单音效、和关键词差超过 0.15 秒），放行的在音效表里留记录；check 只提醒')
    p = c('subs', '新样式字幕图片 → 合成/字幕/，接着自动重拼字幕整轨（job.json 的 subtitle_hide 里的句子不进字幕表）'); p.add_argument('--srt'); p.add_argument('--force', dest='force_over', action='store_true', help='当前审核线引用着要覆盖的文件也照写（不加就停下：先建新一版审核线，2026-11-22 新3）')
    c('subs-track', '字幕图片按帧拼成透明整轨 → 合成/字幕/字幕整轨.mov').add_argument('--force', dest='force_over', action='store_true', help='当前审核线引用着要覆盖的文件也照写（不加就停下：先建新一版审核线，2026-11-22 新3）')
    c('subs-check', '逐条把字幕叠到当时画面上检查 → 合成/字幕/检查/')
    p = c('subfix', '改一条字幕里的字并在达芬奇里换掉那一段'); p.add_argument('--n', type=int, required=True); p.add_argument('--old', required=True); p.add_argument('--new', required=True)
    p.add_argument('--srt', action='store_true', help='同时改 SRT 文件'); p.add_argument('--name', help='时间线（默认审核时间线）')
    p = c('nav', '章节导航条 MP4 → 整帧透明片'); p.add_argument('bar'); p.add_argument('--at', type=float, default=0.0, help='从成片第几秒放起'); p.add_argument('--force', dest='force_over', action='store_true', help='当前审核线引用着要覆盖的文件也照写（不加就停下：先建新一版审核线，2026-11-22 新3）')
    p = c('set-format', '把一条时间线设成 4K 画幅（要写 --name；不能是主线）'); p.add_argument('--name')
    p = c('review', '在达芬奇复制主线，搭好卡点审核时间线'); p.add_argument('--name'); p.add_argument('--broll'); p.add_argument('--force-len', action='store_true')
    p.add_argument('--allow-gaps', action='store_true', help='成片上有 ≥0.27 秒停顿也照建（用户要留的停顿）')
    p.add_argument('--changes', help='改动清单 json：在改动处打绿色标记（名称“改：…”、备注写改了什么），不再建待确认线')
    p.add_argument('--extra', help='额外轨道清单 json（花字轨、实拍原声会自动放，别的轨道写这里）')
    c('check', '交审前自检：气口、音效对画面、动画闪烁、露脸段空白、几何遮挡（圈、花字、字幕、人脸）、人声响度底噪、黑名单音效 → 合成/自检结果.json')
    p = c('snap', '时间线快照（改动前后各拍一次再 diff）'); p.add_argument('--name', required=True); p.add_argument('--out')
    p = sp.add_parser('diff', help='比对两个快照'); p.add_argument('a'); p.add_argument('b')
    p = c('stills', '从达芬奇导出关键帧'); p.add_argument('--name', required=True); p.add_argument('--frames', required=True, help='成片帧号，逗号分隔')
    p = c('export', '导出 4K 成片（mp4）'); p.add_argument('--name', help='要导的时间线（默认审核线；不能是主线）'); p.add_argument('--seconds', type=float, help='只导前几秒（测试，最多 30 秒；不做音量平衡，不改音效表/音量表）')
    p.add_argument('--codec', default='H265')
    p.add_argument('--out', help='写成 .mp4/.mov 结尾就直接导成这个文件；写文件夹就放进去；不写：整片导到 03_成片/YYMMDD_项目名.mp4（同名旧版挪进 历史/）＋同名 .srt')
    p.add_argument('--user-ok', metavar='用户原话', help='整片导出必须带：用户在对话里看完达芬奇里的审核线后说可以导出的原话（逐字照抄，不是 AI 的转述），记进 job.json 的 export_ok。没有就不导；试导 --seconds 不用')
    p.add_argument('--未看样张用户同意', dest='unseen_ok', help='有用户没看过样张的动画镜头时（check 会列出），用户同意照导的原话；不写就按 --user-ok 的原话记进导出记录')
    g = p.add_mutually_exclusive_group()   # 默认先用达芬奇 21.1 原生“标准化音频电平”平衡（人声真峰值 -1、音效各自 -26 LKFS），发现手调就停下
    g.add_argument('--balance', dest='balance', action='store_const', const=True, default=None, help='强制平衡，连手调过的音量也覆盖')
    g.add_argument('--no-balance', dest='balance', action='store_const', const=False, help='不平衡，按审核线上现在的音量直接导')
    p = c('export-peak', '只重跑导出后的“量响度和真峰值、超了就限幅”这一步（export 导完但量不出来时用）'); p.add_argument('--file', required=True, help='已导出的成片')
    p = c('voice-polish', '口播降噪修音：审核线上达芬奇人声隔离渲纯口播 → ffmpeg 修音 → 放“口播（隔离修音）”轨、关音频 1；以后 review/export 都按它')
    p.add_argument('--name', help='时间线（默认审核线）'); p.add_argument('--amount', type=int, default=70, help='人声隔离强度（默认 70）')
    p = c('aroll-polish', '剪口播交付后直接修音（2026-11-27 261114 新1）：不要动画项目，在主线副本「v4_修音_<主线时间>」上做 voice-polish，修好的口播放到主线上（主线加修音轨、关音频 1；做完副本收起来）；dir 写剪口播工程（<片名>_AI剪辑）')
    p.add_argument('--amount', type=int, default=70, help='人声隔离强度（默认 70）')
    a = ap.parse_args()
    if a.cmd == 'init': return cmd_init(a)
    if a.cmd == 'note': return cmd_note(a)
    if a.cmd == 'assume':
        from thinkcut import draft; return draft.assume_cmd(Job(a.dir), a.text, a.clear)
    if a.cmd == 'diff':
        from thinkcut import resolve; return resolve.diff(a.a, a.b)
    if a.cmd == 'doctor':
        from thinkcut import doctor; sys.exit(0 if doctor.run(Job(a.dir) if a.dir else None) else 1)
    if a.cmd == 'resolve-status':
        from thinkcut import resolve; print(json.dumps(resolve.live_status(), ensure_ascii=False, indent=1)); return
    if a.cmd == 'aroll-polish':
        from thinkcut import voice; return voice.aroll_cmd(a.dir, a.amount)
    job = Job(a.dir)
    if a.cmd in HEAVY:                            # CPU 重的本地渲染：设了 THINKCUT_RENDER_GATE 时过渲染闸门（bin/render_gate.py，2026-12-01），同时最多几个，多的排队
        with render_slot(a.cmd): return run_cmd(a, job)
    return run_cmd(a, job)


HEAVY = ('aroll-render', 'anim-render', 'anim-assemble', 'anim-labelcheck', 'pip', 'subs', 'placeholder-images')


def run_cmd(a, job):
    if getattr(a, 'force_over', False):           # subs/subs-track/pip/anim-assemble/anim-render/nav 的 --force：当前审核线引用着也覆盖（2026-11-22 新3）
        from thinkcut.common import allow_overwrite; allow_overwrite()
    from thinkcut import aroll, beats, anim, overlay, sfx, subs, resolve, status, check, voice
    if a.cmd == 'check': sys.exit(0 if check.run(job) else 1)
    if a.cmd == 'placeholder-images':
        from thinkcut import draft; return draft.gen_images(job, a.shots.split(',') if a.shots else None, a.force, a.workers)
    {'status': lambda: status.run(job), 'nav-target': lambda: status.nav_target(job), 'nav-draft': lambda: status.nav_draft(job, a.chapter, a.force),
     'words': lambda: aroll.cut(job, a.cut) if a.cut else aroll.words(job), 'aroll-render': lambda: aroll.render(job), 'beats': lambda: beats.run(job),
     'anim-new': lambda: anim.new(job), 'anim-build': lambda: anim.build(job),
     'anim-render': lambda: anim.render(job, a.all, a.t_from, a.t_to, Path(a.out) if a.out else None, preview=not a.full4k, n_workers=a.workers),
     'anim-stills': lambda: anim.stills(job, a.t.split(',')),
     'blender-new': lambda: anim.blender_new(job, a.name), 'hf-new': lambda: anim.hf_new(job, a.name), 'anim-assemble': lambda: anim.assemble(job), 'anim-labelcheck': lambda: anim.label_check(job, a.step, a.w, a.shots.split(',') if a.shots else None, a.workers),
     'anim-confirm': lambda: anim.confirm_cmd(job, a.kind, a.project, a.shots.split(','), [f for f in a.files.split(',') if f], a.words, a.check, a.label, a.pick, a.waive),
     'anim-gate': lambda: say('可以渲染' if not (g := anim.gate(job, Path(a.project), a.shots.split(','), a.full)) else '还不能渲染：\n- ' + '\n- '.join(g)), 'pip': lambda: overlay.pip(job), 'sfx': lambda: sfx.run(job, a.allow_sounds),
     'subs': lambda: subs.render(job, a.srt, with_track=True), 'subs-track': lambda: subs.track(job), 'subs-check': lambda: subs.sheet(job),
     'subfix': lambda: resolve.subfix(job, a.n, a.old, a.new, a.name, a.srt), 'nav': lambda: overlay.nav(job, a.bar, a.at),
     'set-format': lambda: resolve.set_format(job, a.name), 'review': lambda: resolve.review(job, a.name, a.broll, a.force_len, a.allow_gaps, a.changes, a.extra),
     'snap': lambda: resolve.snap(job, a.name, a.out), 'stills': lambda: resolve.stills(job, a.name, [int(x) for x in a.frames.split(',')]),
     'export-peak': lambda: resolve.limit_peak(Path(a.file).expanduser()),
     'voice-polish': lambda: voice.run_cmd(job, a.name, a.amount),
     'export': lambda: resolve.export(job, a.name, a.out, a.codec, seconds=a.seconds, balance=a.balance, user_ok=a.user_ok, unseen_ok=a.unseen_ok)}[a.cmd]()


if __name__ == '__main__':
    main()
