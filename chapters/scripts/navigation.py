#!/usr/bin/env python3
"""Deterministic subtitle preparation, reusable presets and navigation rendering."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import wave
from fractions import Fraction

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ.get("DBS_VIDEO_NAV_HOME", str(ROOT / "配置")))   # 2026-10-29：默认用 NAS 上这份，不读 Mac 的 ~/.dbs

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write(path, data):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def number(value):
    # Only numeric seconds or explicit HH:MM:SS.mmm. Never guess MM:SS vs frames.
    if isinstance(value, str) and ":" in value:
        if not re.fullmatch(r"\d{2,}:\d{2}:\d{2}[.,]\d{3}", value):
            raise ValueError("时间必须为数值秒或 HH:MM:SS.mmm，拒绝歧义时间：" + value)
        h, m, s = value.replace(",", ".").split(":")
        if int(m) >= 60 or float(s) >= 60:
            raise ValueError("非法时间：" + value)
        value = int(h) * 3600 + int(m) * 60 + float(s)
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError("时间必须为非负有限值")
    return result

def stamp(value):
    ms = round(value * 1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"

def subtitles(path):
    text = Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    entries = []
    for index, block in enumerate(re.split(r"\n\s*\n", text.strip()), 1):
        lines = block.splitlines()
        timing = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing is None:
            raise ValueError(f"第 {index} 个字幕块没有时间戳")
        match = re.fullmatch(r"\s*(\d{2,}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2,}:\d{2}:\d{2}[,.]\d{3})\s*", lines[timing])
        if not match:
            raise ValueError(f"第 {index} 个字幕块时间戳无效")
        start, end = map(number, match.groups())
        content = "\n".join(lines[timing + 1:])
        if end <= start or not content.strip():
            raise ValueError(f"第 {index} 个字幕块为空或持续时间无效")
        entries.append(dict(id=index, start=start, end=end, text=content))
    if not entries:
        raise ValueError("字幕为空")
    warnings = []
    if entries != sorted(entries, key=lambda x: (x["start"], x["id"])):
        warnings.append("字幕原始顺序异常，已按时间排序；原始 id 保留")
    entries.sort(key=lambda x: (x["start"], x["id"]))
    furthest = 0
    for row in entries:
        if row["start"] < furthest:
            warnings.append(f"字幕 {row['id']} 与前文存在时间重叠，需审核板块边界")
        furthest = max(furthest, row["end"])
    return entries, warnings

def executable(name, override=None):
    result = override or os.environ.get(name.upper()) or shutil.which(name)
    if not result and name == "ffmpeg":
        try:
            import imageio_ffmpeg
            result = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            pass
    if not result:
        raise ValueError(f"缺少 {name}，请提供路径或安装依赖")
    return result

def probe(path, tool=None):
    command = [executable("ffprobe", tool), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    result = json.loads(subprocess.check_output(command, text=True))
    return result

def preset(name=None):
    if name:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
            raise ValueError("预设名仅支持英文小写、数字、下划线和连字符")
        return read(CONFIG / "presets" / (name + ".json"))
    config = CONFIG / "config.json"
    if config.exists():
        return preset(read(config)["default_preset"])
    return read(ROOT / "assets/blue.json")

LEGACY_CARET = ("caret", "caret_width_ratio", "caret_height_ratio")


def legacy_caret_note(project):
    """project.json 的 style 里留着旧外观的播放头覆盖（蓝色 caret、细 caret）时给一句提醒（2026-11-30 261114：
    新外观里 caret 是正在播那一章的圆点颜色，后台 AI 把下午旧外观“去掉播放键”的蓝 caret 又抄回来，圆点变蓝，新外观被改回去）。没有就空串。"""
    style = project.get("style") or {}
    keys = [k for k in LEGACY_CARET if k in style]
    if not keys:
        return ""
    return ("提醒：project.json 的 style 里写着 " + "、".join(f"{k}={style[k]}" for k in keys) +
            "——这是旧外观为了去掉播放键加的覆盖。新外观（2026-11-30）里 caret 是正在播那一章圆点的颜色，写了会把新外观改掉；"
            "用户没在反馈记录里明说要这样，就把这几项从 style 里删掉再出条。")


def validate(project, base):
    if project.get("schema_version") != 1:
        raise ValueError("不支持的项目版本")
    target = project["target"]
    w, h, nh = (target[k] for k in ("width", "height", "nav_height"))
    if any(type(x) is not int or x <= 0 or x % 2 for x in (w, h, nh)) or nh >= h:
        raise ValueError("画布与导航尺寸必须为正偶数，导航高度小于画布高度")
    try:
        fps = Fraction(str(target["fps"]))
    except (ValueError, ZeroDivisionError):      # "30/0" 分母为零、"abc" 不是数字
        raise ValueError(f"目标帧率写法不对：{target['fps']!r}。请写成数字（如 30）或分数字符串（如 \"30000/1001\"），分母不能是 0") from None
    if fps <= 0 or fps > 240:
        raise ValueError("目标帧率必须在 (0, 240]，分数帧率用 30000/1001 等字符串")
    duration = number(project["duration"])
    start, end = map(number, project["coverage"])
    if not 0 <= start < end <= duration:
        raise ValueError("覆盖时间必须位于原片总时长内")
    if project["source"].get("video"):
        video = (base / project["source"]["video"]).resolve()
        stat = video.stat()
        for key, actual in (("video_size", stat.st_size), ("video_mtime_ns", stat.st_mtime_ns)):
            if key in project["source"] and project["source"][key] != actual:
                raise ValueError("原视频版本已变化，需重新核对时间轴")
    source = (base / project["source"]["subtitles"]).resolve() if project["source"].get("subtitles") else None
    entries, warnings = subtitles(source) if source else ([], [])
    if source and digest(source) != project["source"].get("sha256"):
        raise ValueError("字幕已变化：请重新分析或核对章节，禁止沿用旧时间轴")
    if max((x["end"] for x in entries), default=0) > duration + 1 / float(fps):
        raise ValueError("字幕超出原片总时长，需核对素材版本")
    if warnings and not project.get("subtitle_warnings_reviewed"):
        raise ValueError("字幕异常尚未审核：" + "; ".join(warnings[:5]))
    style = project.get("style") or preset(project.get("preset"))
    default = read(ROOT / "assets/blue.json")
    style = {**default, **style}
    if style["background_mode"] not in BACKGROUND_MODES:
        raise ValueError(f"background_mode 只能是 {'、'.join(BACKGROUND_MODES)}，现在是 {style['background_mode']!r}")
    style.update(BACKGROUND_MODES[style["background_mode"]])      # 底的三种做法一起带上它的字色和阴影；opaque 什么都不改，老项目一个像素不变
    for key in ("background_alpha", "shadow_alpha"):
        if not isinstance(style[key], (int, float)) or isinstance(style[key], bool) or not 0 <= style[key] <= 1:
            raise ValueError(f"{key} 必须是 0 到 1 之间的数")
    if not isinstance(style["label_squeeze_min"], (int, float)) or isinstance(style["label_squeeze_min"], bool) or not 0.3 <= style["label_squeeze_min"] <= 1:
        raise ValueError("label_squeeze_min（字最多压窄到几成）必须在 0.3 到 1 之间，1 就是不压窄")
    for key in ("background", "foreground", "progress", "track", "track_current", "label_dim", "caret", "dot"):
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", style[key]):
            raise ValueError(f"{key} 必须为 #RRGGBB")
    for key in default:
        if key.endswith("_ratio") and (not isinstance(style[key], (int, float)) or not 0 < style[key] < 0.5):
            raise ValueError(f"非法布局比例：{key}")
    if style["title_ratio"] <= style["question_ratio"]:
        raise ValueError("第一行字号必须大于第二行")
    if style["layout"] not in ("focus", "proportional"):
        raise ValueError(f"layout 只能是 focus（正在讲的那章放大）或 proportional（按时长等比例），现在是 {style['layout']!r}")
    if style["segment"] not in ("fill", "text", "duration", "mix"):
        raise ValueError(f"segment 只能是 fill（正在讲的章占约 focus_ratio）、text（段长跟字走）、duration（段长按时长）或 mix（字宽＋按时长分剩下的），现在是 {style['segment']!r}")
    for key, low, high in (("segment_min_chars", 0, 10), ("focus_scale", 1, 3), ("focus_near_scale", 1, 3), ("focus_min_chars", 0, 10), ("focus_seconds", 0, 3)):
        if not isinstance(style[key], (int, float)) or isinstance(style[key], bool) or not low <= style[key] <= high:
            raise ValueError(f"{key} 必须在 {low} 到 {high} 之间")
    def frame(t):
        return math.floor(Fraction(str(t)) * fps + Fraction(1, 2))
    first, last = frame(start), frame(end)
    if last - first < 2:
        raise ValueError("覆盖区间至少需要两帧")
    cursor, rows, closed, active = start, [], set(), None
    for index, segment in enumerate(project["segments"], 1):
        a, b = number(segment["start"]), number(segment["end"])
        if abs(a - cursor) > 0.000001 or b <= a:
            raise ValueError("板块必须连续、无重叠、无缺口；跳过开头用 coverage")
        if any(not isinstance(segment.get(k), str) or not segment[k].strip() or "\n" in segment[k] for k in ("chapter", "title")):
            raise ValueError("章节 id 和标题必须为非空单行文字")
        if not isinstance(segment.get("question", ""), str) or "\n" in segment.get("question", ""):
            raise ValueError("第二行必须为单行文字或空字符串")
        if segment["chapter"] != active:
            if segment["chapter"] in closed:
                raise ValueError("大章节必须连续；回顾内容应使用独立章节 id")
            if active is not None:
                closed.add(active)
            active = segment["chapter"]
        fa, fb = frame(a), frame(b)
        if fb <= fa:
            raise ValueError("存在不足一帧的板块")
        selected = [x for x in entries if a <= x["start"] < b]
        if not selected:
            evidence = segment.get("visual_evidence", [])
            if not evidence or any(not isinstance(e, dict) or not a <= number(e.get("time", -1)) < b or not isinstance(e.get("note"), str) or not e["note"].strip() for e in evidence):
                raise ValueError(f"板块 {index} 没有字幕；必须提供区间内实际查看画面的 visual_evidence 时间和说明")
        rows.append({**segment, "question": segment.get("question", ""), "start": a, "end": b, "frame_start": fa-first, "frame_end": fb-first,
                     "first_subtitle": selected[0] if selected else None, "last_subtitle": selected[-1] if selected else None, "index": index})
        cursor = b
    if not rows or abs(cursor - end) > 0.000001:
        raise ValueError("板块未覆盖全部 coverage 区间")
    chapters = None
    if style["background_alpha"] < 1 and not any("label" in s for s in project["segments"]):
        raise ValueError("半透明／透明底只支持短标签样式（板块写 label）；旧的两行文字样式只能不透明黑底")
    if any("label" in s for s in project["segments"]):      # 短标签样式：进度条按大章节分段，每段下面写几个字
        chapters = []
        for row in rows:
            if chapters and chapters[-1]["chapter"] == row["chapter"]:
                chapters[-1].update(end=row["end"], frame_end=row["frame_end"])
                continue
            label = row.get("label")
            if not isinstance(label, str) or "\n" in label:
                raise ValueError(f"第 {len(chapters)+1} 段缺短标签：每个大章节的第一个板块都要写 label（单行；实在放不下可以写空字符串）")
            chapters.append(dict(chapter=row["chapter"], title=row["title"], label=label.strip(), start=row["start"], end=row["end"],
                                 frame_start=row["frame_start"], frame_end=row["frame_end"], first_subtitle=row["first_subtitle"]))
        unit = min(w, h)      # 字号、线粗、高度按画布短边算：横屏 3840 宽时字和竖屏一样大，不会撑成两倍
        bar(style, w, unit, last-first, chapters)
        font = round(unit*style["label_ratio"])
        smin, pad = style["label_squeeze_min"], squeeze_pad(unit)
        focus = style["layout"] == "focus"
        if focus:      # 聚焦放大：检查的是这一章正在讲、放大到位时的宽度和字号（别的时候字被压窄或裁掉也不出界）
            for i, c in enumerate(chapters):
                widths, fonts, *spaces = focus_target(style, w, unit, chapters, i)
                c["x"], c["w"] = place(style, w, unit, widths, i, *spaces)[i]
                c["font"] = round(fonts[i])
        for n, c in enumerate(chapters, 1):
            font = c.get("font", font)
            c["max_chars"] = max(0, int(c["w"] // font))
            c["squeeze"] = 1.0
            wide = label_width(c["label"], font) if c["label"] else 0      # 空标签不占宽度，极短的段也能写
            if wide > c["w"]:      # 放不下先把字横向压窄（字高不变），压到下限还放不下才报错；这里按保守估算，真正压多少 render 时按实测宽度算
                k = (c["w"] - pad) / wide
                if k < smin:
                    more = f"；字太宽时会自动横向压窄，压到最窄 {smin:.0%} 也只能放 {max(0, int((c['w'] - pad) / (font * smin)))} 个汉字" if smin < 1 else ""
                    raise ValueError(f"第 {n} 段短标签「{c['label']}」放不下：这一段最多 {c['max_chars']} 个汉字{more}，请换短一点的词（不缩小字号、不截断）")
                c["squeeze"] = round(k, 4)
        line = math.ceil(font*LABEL_LINE)
        need = content_height(style, unit)
        if need > nh:
            raise ValueError(f"导航高度不够：短标签样式在这个宽度下至少要 {need + need % 2}，现在是 {nh}")
    return dict(rows=rows, style=style, fps=str(fps), width=w, height=nh, frames=last-first, chapters=chapters, unit=min(w, h),
                placement=first / float(fps), end=last / float(fps), warnings=warnings,
                source_path=str(source) if source else None, source_sha256=digest(source) if source else None)

# 导航条底的三种做法（2026-11-21 新19：261117 用户要“不要黑底”，本片是做成半透明深色底）。background_mode 写进 style，一起决定底的透明度、没播到的标签字色和字的暗影。
# opaque：不透明黑底（老样子）；dim：半透明深色底（45% 黑）＋标签暗影，亮画面上白字也看得清；clear：完全透明底，靠加重的暗影托字。
BACKGROUND_MODES = {
    "opaque": {},
    "dim": {"background_alpha": 0.45, "label_dim": "#C4C4C4", "shadow_alpha": 0.6},
    "clear": {"background_alpha": 0.0, "label_dim": "#E6E6E6", "shadow_alpha": 0.9},
}

def squeeze_pad(unit):
    """字被压窄时，两侧给相邻标签留的总空隙（短边 2160 时 12 像素）。"""
    return max(2, round(unit*0.0055))

LABEL_LINE = 1.45      # 短标签一行占的高度 ÷ 字号：PingFang 在 AppKit 里实测 1.40（含行距，取整后最多约 1.41），留余量；validate、swift、Pillow 都用这一个数

def label_width(text, font):
    """短标签宽度的保守估算（宁大勿小）：按 PingFang 粗体实测每类字符的最宽值再留余量。"""
    total = 0
    for ch in text:
        if ch in "WMmw@%":
            k = 1.0       # 宽字母：W 实测 0.95、% 0.99
        elif ch == " ":
            k = 0.35      # 空格 0.33
        elif "A" <= ch <= "Z":
            k = 0.8       # 其它大写最宽 O/Q 0.78
        elif ch.isascii() and ch.isalnum():
            k = 0.65      # 数字 0.60，其它小写最宽 0.60
        elif ch.isascii() and ch.isprintable():
            k = 0.8       # 其它英文标点最宽 & 0.75
        else:
            k = 1.0       # 汉字、全角标点、emoji 和其它非 ASCII 字符按全宽
        total += font*k
    return total

def bar(style, w, unit, count, chapters):
    """短标签样式的横向位置：算出每段的 x 和宽度，校验、画图、编码共用一套数。"""
    margin = round(w*style["margin_ratio"])
    tw = w-2*margin
    gap = max(2, round(unit*style["label_gap_ratio"]))
    edges = [margin+round(tw*c["frame_start"]/count) for c in chapters] + [margin+tw]
    for i, c in enumerate(chapters):
        c["x"] = edges[i] + (gap-gap//2 if i else 0)
        c["w"] = max(0, edges[i+1] - (gap//2 if i < len(chapters)-1 else 0) - c["x"])      # 比段间小缝还窄的段宽度记 0
    return margin, tw, gap, edges

# ---- 聚焦放大（2026-11-30 用户：“到这个时间段的时间线的时候，就给它放大一些，然后把它整体的文字也放大一些”）----
# style 的 layout：focus＝正在讲的那章占约 focus_ratio 的宽、字放大 focus_scale 倍，相邻两章字 focus_near_scale 倍，其它章按时长分剩下的宽、
# 每章至少 focus_min_chars 个字宽；换章时宽度和字号用 focus_seconds 秒 ease-out 过渡。proportional＝老的按时长等比例（不写 layout 就是它，老项目不变）。
def focus_target(style, w, unit, chapters, now):
    """第 now 章正在讲、放大到位时每章的宽度（浮点，不含段间小缝）和字号（浮点）。
    别的章至少给到“标签压窄到下限能放下”的宽（不少于 focus_min_chars 个字宽）；地方不够时先让正在讲的章让出一些（不少于它的标签不压窄的宽），
    还不够才把别的章按比例缩、字被裁。"""
    margin = round(w*style["margin_ratio"])
    gap, n = max(2, round(unit*style["label_gap_ratio"])), len(chapters)
    avail = w - 2*margin - gap*(n-1)
    font, pad, smin = round(unit*style["label_ratio"]), squeeze_pad(unit), style["label_squeeze_min"]
    fonts = [font*(style["focus_scale"] if i == now else style["focus_near_scale"] if abs(i-now) == 1 else 1) for i in range(n)]
    d = [c["frame_end"]-c["frame_start"] for c in chapters]
    if style["segment"] != "fill":
        return segment_target(style, avail, fonts, d, chapters, now, pad)
    mins = [0.0 if i == now else max(fonts[i]*style["focus_min_chars"], label_width(c["label"], fonts[i])*smin+pad if c["label"] else 0)
            for i, c in enumerate(chapters)]
    need = label_width(chapters[now]["label"], fonts[now])+pad if chapters[now]["label"] else 0
    focus = max(style["focus_ratio"]*avail, avail*d[now]/sum(d))      # 本来就长过 42% 的章不缩
    if focus+sum(mins) > avail:
        focus = max(avail-sum(mins), min(focus, need))
    if focus+sum(mins) > avail:
        mins = [m*(avail-focus)/sum(mins) for m in mins]
    widths = [0.0]*n
    widths[now] = focus
    left, free = avail-focus, [i for i in range(n) if i != now]
    while free:      # 按时长分剩下的；分到不足最小宽度的给最小宽度，其余再按时长分
        share = sum(d[i] for i in free)
        small = [i for i in free if left*d[i]/share < mins[i]]
        if not small:
            for i in free:
                widths[i] = left*d[i]/share
            left = 0
            break
        for i in small:
            widths[i] = mins[i]
            left -= mins[i]
            free.remove(i)
    widths[now] += left      # 别的章都只拿到最小宽度时，剩的给正在讲的
    return widths, fonts

# segment：聚焦放大时每章那段进度条多长（2026-12-01 用户看 261114：“底下对应的时间线我觉得跟文字一样长……要不然观众看不出来每个章节时间长短的区别”）。
# fill＝老样子（正在讲的占约 focus_ratio，别的按时长分剩下的）；text＝段长跟字走（字宽，短字至少 segment_min_chars 个字宽，多出来的地方匀进段间空隙）；
# duration＝段长按时长（正在讲的章按 focus_scale 倍时长算、相邻 focus_near_scale 倍），最短不短于字宽；mix＝字宽＋剩下的地方按时长分。
def segment_target(style, avail, fonts, d, chapters, now, pad):
    n = len(chapters)
    short = style["segment_min_chars"] if style["segment"] == "text" else 0      # 只有 text 给短字多留一点；duration、mix 的下限就是字宽，好把地方让给时长
    text = [max(label_width(c["label"], fonts[i])+pad, fonts[i]*short) if c["label"] else fonts[i] for i, c in enumerate(chapters)]
    weight = [d[i]*(style["focus_scale"] if i == now else style["focus_near_scale"] if abs(i-now) == 1 else 1) for i in range(n)]
    if sum(text) >= avail:      # 字宽加起来都放不下：按字宽比例缩（字压窄，压到下限裁掉），空隙不加
        return [t*avail/sum(text) for t in text], fonts, [0.0]*(n-1)
    left = avail-sum(text)
    if style["segment"] == "text":
        return text, fonts, [left/(n-1)]*(n-1) if n > 1 else []
    if style["segment"] == "mix":
        return [t+left*weight[i]/sum(weight) for i, t in enumerate(text)], fonts, [0.0]*(n-1)
    widths, left, free = [0.0]*n, avail, list(range(n))      # duration：按时长分，分到比字宽短的给字宽，其余再按时长分
    while free:
        share = sum(weight[i] for i in free)
        small = [i for i in free if left*weight[i]/share < text[i]]
        if not small:
            for i in free:
                widths[i] = left*weight[i]/share
            break
        for i in small:
            widths[i] = text[i]
            left -= text[i]
            free.remove(i)
    return widths, fonts, [0.0]*(n-1)

def place(style, w, unit, widths, now, spaces=None):
    """把每章宽度（浮点）排成整数像素的 (x, 宽)：每章宽度各自四舍五入（宽度跟着浮点单调变，过渡时不抖 1 像素），
    零头归正在讲的那章；最后一章右沿正好在条尾。"""
    margin = round(w*style["margin_ratio"])
    gap = max(2, round(unit*style["label_gap_ratio"]))
    ints = [round(x) for x in widths]
    more = [round(x) for x in spaces] if spaces else [0]*(len(widths)-1)      # segment=text 时段间多出来的空隙（浮点，各自四舍五入）
    ints[now] += w - 2*margin - gap*(len(widths)-1) - sum(ints) - sum(more)
    out, x = [], margin
    for i, wd in enumerate(ints):
        out.append((x, max(0, wd)))
        x += wd + gap + (more[i] if i < len(more) else 0)
    return out

def ease(k):
    return 1-(1-k)**3      # ease-out：先快后慢

def focus_pieces(spec):
    """聚焦放大的整条时间安排：[{a, b, now, segs: [(x, 宽)], fonts: [整数字号]}]，a..b-1 帧画面不变。
    每章稳定期一段；换章后的 focus_seconds 秒逐帧一段（宽度、字号从上一帧的样子按 ease-out 走到这章放大到位）。章比过渡还短时下一章从半路接着走。"""
    s, w, u, chs = spec["style"], spec["width"], spec["unit"], spec["chapters"]
    T = max(1, round(s["focus_seconds"]*float(Fraction(spec["fps"]))))
    pieces, prev = [], None
    def add(a, b, now, state):
        pieces.append(dict(a=a, b=b, now=now, segs=place(s, w, u, state[0], now, state[2] if len(state) > 2 else None), fonts=[round(f) for f in state[1]]))
    for i, c in enumerate(chs):
        target = focus_target(s, w, u, chs, i)
        a, b = c["frame_start"], c["frame_end"]
        if prev is not None:
            for f in range(a, min(b, a+T)):
                k = ease((f-a+1)/T)
                state = target if k >= 1 else tuple([p+(q-p)*k for p, q in zip(prev[j], target[j])] for j in range(len(target)))      # 最后一帧直接用到位的样子，免得浮点误差差 1 像素
                add(f, f+1, i, state)
            a, prev = min(b, a+T), (state if b < c["frame_start"]+T else target)
        if a < b:
            add(a, b, i, target)
            prev = target
    return pieces

def focus_head(spec, piece, f):
    """聚焦放大时第 f 帧的进度头 x（整数）：正在讲那章从左头走到右头，第一帧在左头、最后一帧在右头。返回 (进度头, 圆点贴图左上角 x 偏移)。"""
    s, u = spec["style"], spec["unit"]
    c = spec["chapters"][piece["now"]]
    x, wd = piece["segs"][piece["now"]]
    d = dot_size(s, u)
    off = d//2 + max(2, round(d*0.25))
    n = c["frame_end"]-c["frame_start"]-1
    dot = math.floor((x-off) + wd*(f-c["frame_start"])/n + 0.5) if n > 0 else x+wd-off      # 和 overlay 表达式同一个算式，逐位一致
    return dot+off, off

def dot_size(style, u):
    """进度头小圆点的直径（比进度条粗，盖住进度的方头）。"""
    th = max(2, round(u*style["track_height_ratio"]))
    return max(th+4, round(u*style["dot_ratio"]))

def content_height(style, u):
    """短标签样式内容的总高：一行标签＋标签和条之间的空＋条的一半＋圆点的一半（圆点上下都比条凸出来）。"""
    font, th = biggest_font(style, u), max(2, round(u*style["track_height_ratio"]))
    return math.ceil(font*LABEL_LINE) + round(u*style["label_bar_gap_ratio"]) + th//2 + math.ceil(dot_size(style, u)/2)

def biggest_font(style, u):
    """标签最大的字号：等比例时就是 label_ratio 的字号，聚焦放大时是放大后的字号（高度按它留）。"""
    font = round(u*style["label_ratio"])
    return round(font*style["focus_scale"]) if style.get("layout") == "focus" else font

def rise(style, u, nh):
    """短标签样式的纵向位置（2026-11-30 新样式：标签在上、进度条在下，整体上下居中）。返回 (进度条顶 y, 标签顶 y)。
    聚焦放大时标签顶是最大那个字的顶；各章字号不同，每个标签的底都贴在条上方同一处。"""
    font = biggest_font(style, u)
    label_top = max(0, (nh - content_height(style, u))//2)
    return label_top + math.ceil(font*LABEL_LINE) + round(u*style["label_bar_gap_ratio"]), label_top

def disc(path, d, g, color):
    """进度头的小圆点：直径 d 的实心圆（边缘抗锯齿），外面 g 像素一圈淡淡的暗影，亮画面上也看得见。不依赖 Pillow。"""
    import struct, zlib
    rgb = bytes(int(color[i:i+2], 16) for i in (1, 3, 5))
    size, r, c, raw = d+2*g, d/2, (d+2*g)/2, bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            dist = math.hypot(x+0.5-c, y+0.5-c)
            core = min(1.0, max(0.0, r-dist+0.5))
            shade = 0.35*math.exp(-((max(0.0, dist-r))/(g/1.6))**2) if dist > r-1 else 0.0
            a = core + shade*(1-core)
            col = bytes(round(v*core/a) if a else 0 for v in rgb)
            raw += col + bytes([round(255*a)])
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data) & 0xffffffff)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))

# ---- 章节文案确认（2026-11-14 用户定）：导航条上的字先出确认单给用户看，确认后才能 render ----
OUTLINE, CONFIRMED = "章节文案.md", "章节文案确认.json"

def wording(project):
    """观众看得到的字的指纹；只改时间不用重新确认。"""
    rows = [[s["chapter"], s["title"], s.get("question", "")] + ([s["label"]] if "label" in s else []) for s in project["segments"]]
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()

def confirmed(project, base):
    path = Path(base) / CONFIRMED
    return path.is_file() and read(path).get("wording") == wording(project)

def outline(project_path):
    """生成《章节文案.md》：按大章节分组列出每个小问题、起止时间和这段第一句字幕。"""
    project_path = Path(project_path).resolve()
    project = read(project_path)
    spec = validate(project, project_path.parent)
    clock = lambda t: f"{int(t)//60:02}:{int(t)%60:02}"
    groups = []
    for row in spec["rows"]:
        if not groups or groups[-1][0]["chapter"] != row["chapter"]:
            groups.append([])
        groups[-1].append(row)
    done = confirmed(project, project_path.parent)
    when = read(project_path.parent / CONFIRMED).get("confirmed_at", "") if done else ""
    if spec["chapters"]:
        cell = lambda text: str(text).replace("|", "｜").replace("\n", " ")
        lines = ["# 章节文案确认单", "",
                 "导航条上只显示进度条下面的短标签。请看两样：每段的短标签用词对不对、分段的位置对不对。",
                 f"短标签字数有上限（段越短能写的越少）。字稍多放不下时，字会自动横向压窄（字高不变，最窄压到 {spec['style']['label_squeeze_min']:.0%}）；压到最窄还放不下要换短词，不会缩小字号或截断。" if spec["style"]["label_squeeze_min"] < 1 else "短标签字数有上限（段越短能写的越少），放不下时要换短词，不会缩小或截断。",
                 "", "状态：" + (f"已确认（{when}）" if done else "待确认。确认之前不会做导航条。"),
                 "", f"进度条分 {len(spec['chapters'])} 段。", "",
                 "| 段 | 进度条下的短标签 | 这段最多几个字 | 起止 | 完整章节名（不显示） | 这一段第一句字幕 |", "|---|---|---|---|---|---|"]
        for k, c in enumerate(spec["chapters"], 1):
            first = c["first_subtitle"]["text"] if c["first_subtitle"] else "（这段没有字幕）"
            note = f"（会压窄到 {c['squeeze']:.0%}）" if c["squeeze"] < 1 else ""      # 按保守估算，真实压窄比例通常更小一点
            lines.append(f"| {k} | {cell(c['label'] or '（空着）')}{note} | {c['max_chars']} | {clock(c['start'])}–{clock(c['end'])} | {cell(c['title'])} | {cell(first)} |")
        target = project_path.parent / OUTLINE
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"outline": str(target), "chapters": len(spec["chapters"]), "segments": len(spec["rows"]), "confirmed": done}
    lines = ["# 章节文案确认单", "",
             "导航条上会出现的字都在这里。请看三样：大章节的标题对不对、每个小问题的说法对不对、分段的位置对不对。",
             "", "状态：" + (f"已确认（{when}）" if done else "待确认。确认之前不会做导航条。"),
             "", f"全片 {len(groups)} 个大章节，{len(spec['rows'])} 个小问题。", ""]
    for number_, rows in enumerate(groups, 1):
        lines += [f"## {number_}. {rows[0]['title']}（{clock(rows[0]['start'])}–{clock(rows[-1]['end'])}，{len(rows)} 个小问题）", "",
                  "| 序号 | 导航条第二行 | 起止 | 这一段第一句字幕 |", "|---|---|---|---|"]
        for k, row in enumerate(rows, 1):
            second = row["question"] or "（不显示第二行）"
            if row["title"] != rows[0]["title"]:
                second += f"（第一行换成：{row['title']}）"
            first = row["first_subtitle"]["text"] if row["first_subtitle"] else "（这段没有字幕）"
            cell = lambda text: str(text).replace("|", "｜").replace("\n", " ")
            lines.append(f"| {k}/{len(rows)} | {cell(second)} | {clock(row['start'])}–{clock(row['end'])} | {cell(first)} |")
        lines.append("")
    target = project_path.parent / OUTLINE
    target.write_text("\n".join(lines), encoding="utf-8")
    return {"outline": str(target), "chapters": len(groups), "segments": len(spec["rows"]), "confirmed": done}

# ---- 确认只认审片台（2026-11-22 261122 反馈单 新1，Q177 第二次复发）----
# AI 把用户一句笼统的“导航文字还有封面你都一起都可以出”当成对 6 段标签的确认跑了 confirm，用户其实没看过，后来改成 4 段、自己重写了字。
# 现在标准项目的片子 confirm 不收对话里的原话，只认审片台（<片子>/02_制作/自动剪辑/审片工作台/）上用户自己点的：
#   ① 导航文字栏某一项的最新一版，用户最后一次操作是点“可以”，且每段标签要么写在那一版卡片的字里、要么就是用户在页面上自己改的字；
#   ② 或用户点了这一栏顶上的“这一栏定了”，且点了之后这一栏没变过（和审片台 board.col_sig 同一个算法：卡片换版、用户改字、标签变了都算变）。
# 两种都还要：用户在页面上改过字的章节（标记.json 的 nav_labels），project.json 里得已经是用户写的字。
BOARD = "审片工作台"
PUBLISH_HINT = ("把每段短标签写进卡片发到审片台导航文字栏：python3 thinkcut_edit.py workbench <片子目录> --publish 导航文字 --kind 改字 "
                "--title \"请确认导航短标签\" --look \"进度条下的短标签：A／B／C／D。用词或分段不对直接改；没问题点可以\"，"
                "等用户在页面上点“可以”或“这一栏定了”（workbench --list 能看到），再 confirm。对话里的话（哪怕说“都可以出”）不算确认")

def _h(x):
    """和审片台 board._h 同一个算法（指纹前 10 位）。"""
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]

def board_dir(project_path):
    """找这条片子的审片台数据：从 project.json 所在目录往上找 审片工作台/（标准位置是 自动剪辑/导航/project.json → 自动剪辑/审片工作台/）。"""
    for d in list(Path(project_path).resolve().parents)[:4]:
        if (d / BOARD).is_dir():
            return d / BOARD
        if d.name in ("自动剪辑", "02_制作"):
            break
    return None

def thinkcut_project(project_path):
    """是不是标准片子（路径里有 02_制作 或 自动剪辑）：是的话没有审片台也不能按老办法确认。"""
    return any(p.name in ("02_制作", "自动剪辑") for p in Path(project_path).resolve().parents)

def page_chapters(project):
    """审片台导航文字栏上显示的章节（和 workbench.chapters 同一个分法：相邻同 chapter 合成一段，字取第一个板块的 label，没有就 title）。"""
    out = []
    for s in project.get("segments") or []:
        if out and out[-1]["id"] == s.get("chapter"):
            continue
        out.append({"id": s.get("chapter"), "label": s.get("label") or s.get("title") or ""})
    return out

def board_evidence(project, board):
    """按审片台的记录判断导航文字是否算用户确认过。返回 (依据 或 None, 不算的原因列表)。只读。"""
    b = read(board / "审片台.json") if (board / "审片台.json").is_file() else {}
    m = read(board / "标记.json") if (board / "标记.json").is_file() else {}
    nav_labels = m.get("nav_labels") or {}
    chs = page_chapters(project)
    why = []
    for n, c in enumerate(chs, 1):
        mine = nav_labels.get(c["id"])
        if mine is not None and mine != c["label"]:
            why.append(f"用户在审片台把第 {n} 段改成了「{mine}」，project.json 里还是「{c['label']}」：先照用户的字改 project.json、重出 outline")
    if why:
        return None, why
    items = [x for x in b.get("items") or [] if x.get("column") == "导航文字" and not x.get("撤回")]
    # ② 这一栏定了
    rec = (b.get("settled") or {}).get("导航文字")
    if rec:
        sig = []
        for it in items:
            u = next((e for e in reversed(it.get("events") or []) if e.get("type") == "user"), {})
            sig.append([it["id"], it["versions"][-1]["v"], u.get("action"), u.get("pick"), u.get("text")])
        sig.append([[e["id"], e.get("new")] for e in b.get("edits") or [] if e.get("column") == "导航文字"])
        sig.append([[c["id"], nav_labels.get(c["id"], c["label"])] for c in chs])
        if rec.get("sig") == _h(sig):
            return f"审片台：用户点了导航文字栏“这一栏定了”（{rec.get('at', '')}）", []
        why.append(f"用户 {rec.get('at', '')} 点过“这一栏定了”，但之后这一栏变了（卡片换了新版、改了字或标签和当时页面上的不一样），要用户重新看、重新点")
    # ① 最新一版点了“可以”
    for it in items:
        last = it["versions"][-1]
        user = [e for e in it.get("events") or [] if e.get("type") == "user"]
        pubs = [e for e in it.get("events") or [] if e.get("type") == "publish"]
        u = user[-1] if user else None
        if not u or u.get("action") != "可以" or u.get("v") != last["v"] or (pubs and pubs[-1].get("at", "") > u.get("at", "")):
            why.append(f"{it['id']}「{last.get('title', '')}」第 {last['v']} 版用户还没点“可以”" + (f"（最后是{u.get('action')}：{u.get('text', '')}）" if u and u.get("action") != "可以" else ""))
            continue
        text = " ".join(str(last.get(k) or "") for k in ("title", "look", "note"))
        missing = [c["label"] for c in chs if c["label"] and nav_labels.get(c["id"]) != c["label"] and c["label"] not in text]
        if missing:
            why.append(f"用户对 {it['id']} 第 {last['v']} 版点了可以，但那一版卡片里没有这些标签：{'／'.join(missing)}（用户没看过这些字）：把现在的标签写进卡片重新发一版")
            continue
        return f"审片台：用户对导航文字栏 {it['id']} 第 {last['v']} 版点了可以（{u.get('at', '')}）", []
    if not items and not rec:
        why.append("审片台导航文字栏还没有发过要用户确认的卡片，用户也没点过“这一栏定了”")
    return None, why

def confirm(project_path):
    """用户确认过之后才运行；改了任何一个字都要重新确认。标准项目的片子只认审片台上用户点的（新1），不收对话里的原话。"""
    from datetime import datetime
    project_path = Path(project_path).resolve()
    project = read(project_path)
    validate(project, project_path.parent)
    board = board_dir(project_path)
    if board:
        basis, why = board_evidence(project, board)
        if not basis:
            raise ValueError("导航文字还不算用户确认过（只认审片台上用户点的，2026-11-22 261122 反馈单 新1）：" + "；".join(why) + "。" + PUBLISH_HINT)
    elif thinkcut_project(project_path):
        raise ValueError(f"这是标准项目的片子，但没找到审片台数据（{BOARD}/）：先起审片台（python3 thinkcut_edit.py workbench <片子目录>），" + PUBLISH_HINT)
    else:
        basis = "不是标准片子（没有审片台）：按老办法，用户看过《章节文案.md》说了可以"
    record = {"wording": wording(project), "confirmed_at": datetime.now().isoformat(timespec="seconds"), "segments": len(project["segments"]),
              "basis": basis, "labels": [c["label"] for c in page_chapters(project)]}
    (project_path.parent / CONFIRMED).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**record, **outline(project_path)}

def pngs(spec, out):
    rows = []
    for row in spec["rows"]:
        slug = re.sub(r"[^\w\u3400-\u9fff-]+", "_", row["title"])[:36]
        row["image"] = f"{row['index']:02}_{slug}.png"
        rows.append({**row, "png": str(out / row["image"])})
    if spec["chapters"]:
        s, u = spec["style"], spec["unit"]
        (ty, label_top), th = rise(s, u, spec["height"]), max(2, round(u*s["track_height_ratio"]))
        for row in rows:
            now = [c["chapter"] for c in spec["chapters"]].index(row["chapter"])
            state = lambda i: "past" if i < now else "current" if i == now else "future"      # 播完的章整段填满蓝，正在播的章底是灰条、左头一个红圆头（进度由 ffmpeg 接着画），没播的灰条
            row["bar"] = {"y": ty, "h": th, "label_top": label_top, "font": round(u*s["label_ratio"]), "line": math.ceil(round(u*s["label_ratio"])*LABEL_LINE), "segments": [{"x": c["x"], "w": c["w"], "state": state(i)} for i, c in enumerate(spec["chapters"])],
                          "pad": squeeze_pad(u), "squeeze_min": s["label_squeeze_min"],
                          "shadow": {"alpha": s["shadow_alpha"], "blur": max(1, round(u*s["shadow_blur_ratio"])), "dy": max(1, round(u*s["shadow_offset_ratio"]))}}
            row["labels"] = [{"text": c["label"], "x": c["x"], "w": c["w"], "state": state(i)} for i, c in enumerate(spec["chapters"])]
        if s["layout"] == "focus":      # 聚焦放大：一张图管一段画面不变的帧（每章稳定期一张，换章过渡逐帧一张），不再按板块出图
            gap = round(u*s["label_bar_gap_ratio"])
            spec["pieces"] = focus_pieces(spec)
            last = {}
            images = []
            for k, p in enumerate(spec["pieces"], 1):
                c = spec["chapters"][p["now"]]
                slug = re.sub(r"[^\w\u3400-\u9fff-]+", "_", c["label"] or c["title"])[:24]
                p["image"] = last[c["chapter"]] = f"{k:03}_帧{p['a']}_{slug}.png"
                state = lambda i: "past" if i < p["now"] else "current" if i == p["now"] else "future"
                bar_ = dict(rows[0]["bar"], segments=[{"x": x, "w": wd, "state": state(i)} for i, (x, wd) in enumerate(p["segs"])])
                labels = [{"text": c2["label"], "x": x, "w": wd, "state": state(i), "font": f, "line": math.ceil(f*LABEL_LINE),
                           "top": ty-gap-math.ceil(f*LABEL_LINE), "clip": True}
                          for i, (c2, (x, wd), f) in enumerate(zip(spec["chapters"], p["segs"], p["fonts"]))]
                images.append({"png": str(out / p["image"]), "bar": bar_, "labels": labels})
            for row in spec["rows"]:      # timeline.json 里每个板块记它那章最后一张图（稳定期那张）
                row["image"] = last[row["chapter"]]
            rows = images
    render = {"width": spec["width"], "height": spec["height"], "style": spec["style"], "rows": rows}
    write(out / "render-spec.json", render)
    if sys.platform == "darwin" and shutil.which("swift") and not spec["style"].get("font_title_path"):
        subprocess.run([executable("swift"), str(ROOT / "scripts/text.swift"), str(out / "render-spec.json")], check=True)
    else:
        try:
            from PIL import Image, ImageDraw, ImageFilter, ImageFont
        except ImportError as exc:
            raise ValueError("文字渲染需要 macOS Swift/AppKit，或 Pillow 和两种字重的字体路径；先运行 doctor") from exc
        if not all(spec["style"].get(f"font_{field}_path") for field in ("title", "question")):
            raise ValueError("请在 style 指定 font_title_path 和 font_question_path，或使用 macOS Swift/AppKit")
        s, w, h = spec["style"], spec["width"], spec["height"]
        translucent = s["background_alpha"] < 1
        for row in rows:
            img = Image.new("RGBA", (w, h), tuple(int(s["background"][i:i+2], 16) for i in (1, 3, 5)) + (round(255*s["background_alpha"]),)) if translucent else Image.new("RGB", (w, h), s["background"])
            draw = ImageDraw.Draw(img)
            bottom = 0
            if spec["chapters"]:
                bh = row["bar"]["h"]
                for seg in row["bar"]["segments"]:
                    if seg["w"] <= 0:
                        continue
                    by = row["bar"]["y"]
                    draw.rounded_rectangle([seg["x"], by, seg["x"]+seg["w"]-1, by+bh-1], radius=bh/2, fill=s["progress" if seg["state"] == "past" else "track"])
                    if seg["state"] == "current":
                        draw.ellipse([seg["x"], by, seg["x"]+bh-1, by+bh-1], fill=s["caret"])
                for item in row["labels"]:
                    bar = row["bar"]
                    size, top, line = item.get("font", bar["font"]), item.get("top", bar["label_top"]), item.get("line", bar["line"])      # 聚焦放大时每个标签字号、位置各不同
                    if not item["text"] or (item.get("clip") and item["w"] <= 0):
                        continue
                    field = "title" if item["state"] == "current" else "question"
                    font = ImageFont.truetype(s[f"font_{field}_path"], size, index=s.get(f"font_{field}_index", 0))
                    box = draw.textbbox((0, 0), item["text"], font=font, anchor="lt")
                    k = 1.0 if box[2] <= item["w"] else (item["w"]-bar["pad"]) / box[2]      # 放不下就横向压窄（字高不变），压到下限还放不下才报错
                    if item.get("clip") and k < bar["squeeze_min"]:
                        k = bar["squeeze_min"]      # 聚焦放大时没轮到的章太窄：压到下限后超出这一段的部分裁掉
                    elif k < bar["squeeze_min"] or box[3] > line or top+line > h:
                        raise ValueError("短标签超宽（压窄到下限也放不下）或导航高度不足：" + item["text"])
                    color = s["label_dim" if item["state"] == "future" else "foreground"]
                    if k == 1.0 and not bar["shadow"]["alpha"] and not item.get("clip"):
                        draw.text((item["x"], top), item["text"], font=font, fill=color, anchor="lt")
                        continue
                    layer = Image.new("RGBA", (box[2]+8, line+bar["shadow"]["blur"]*4), (0, 0, 0, 0))      # 单独画一层：先暗影后字，再压窄、叠上去
                    if bar["shadow"]["alpha"]:
                        shade = Image.new("RGBA", layer.size, (0, 0, 0, 0))
                        ImageDraw.Draw(shade).text((4, bar["shadow"]["blur"]*2+bar["shadow"]["dy"]), item["text"], font=font, fill=(0, 0, 0, round(255*bar["shadow"]["alpha"])), anchor="lt")
                        layer = shade.filter(ImageFilter.GaussianBlur(bar["shadow"]["blur"]))
                    ImageDraw.Draw(layer).text((4, bar["shadow"]["blur"]*2), item["text"], font=font, fill=color, anchor="lt")
                    if k < 1.0:
                        layer = layer.resize((max(1, round(layer.width*k)), layer.height), Image.LANCZOS)
                    if item.get("clip"):
                        layer = layer.crop((0, 0, min(layer.width, item["w"]+4), layer.height))
                    if translucent:
                        img.alpha_composite(layer, (item["x"]-4, top-bar["shadow"]["blur"]*2))
                    else:
                        img.paste(layer, (item["x"]-4, top-bar["shadow"]["blur"]*2), layer)
            for field in () if spec["chapters"] else ("title", "question"):
                if not row[field]:
                    continue
                font = ImageFont.truetype(s[f"font_{field}_path"], round(w*s[f"{field}_ratio"]), index=s.get(f"font_{field}_index", 0))
                x, y = round(w*s["margin_ratio"]), round(w*s[f"{field}_top_ratio"])
                box = draw.textbbox((0, 0), row[field], font=font, anchor="lt")
                if box[2] > w-2*x or y < bottom or y+box[3] > h-w*(s["track_bottom_ratio"]+s["track_height_ratio"])-8:
                    raise ValueError("文字超宽或高度不足，请调整文案或布局")
                draw.text((x, y), row[field], font=font, fill=s["foreground"], anchor="lt")
                bottom = y+box[3]
            img.save(row["png"])

def draft_note(project, directory):
    """章节文案用户还没确认（或确认后又改了字）时给一句提醒；确认过返回 None。
    2026-11-22 用户定“先做出来再改”（原话：“按照AI的想法直接做就行了，不用来问我，等做完了我边看边改”）：以前（2026-11-14 起）没确认 render 直接拒绝，
    现在照出、标成初稿——用户在审片台审核线的章节标题上直接改字，AI 照改重出；整片导出前用户点审核线“这一栏定了”（连带导航文字）才算定。"""
    if confirmed(project, directory): return None
    return ("【初稿·未确认】章节文案用户还没确认（或确认后又改了字）：按现在的分章先出导航条。"
            "用户在审片台审核线的章节标题上直接改字；改了就照着改 project.json 重出。confirm 照旧可以用来记用户的确认（只认审片台上点的）。")


def render(project_path, output, ffmpeg=None):
    project_path, out = Path(project_path).resolve(), Path(output).resolve()
    project = read(project_path)
    spec = validate(project, project_path.parent)
    note = draft_note(project, project_path.parent)
    if note: print(note, file=sys.stderr, flush=True)      # 2026-11-22 用户定“先做出来再改”：没确认不再拦出条，按 AI 分的章先做，用户在审片台事后改
    ff = executable("ffmpeg", ffmpeg)
    final = None
    if out.suffix.lower() in (".mov", ".mp4"):      # 2026-11-21 新9：第二个参数直接给成片文件名时出这个文件，过程文件放旁边的“<文件名>_导航文件”
        if out.exists():
            raise ValueError(f"{out} 已经有了，换个名字或先挪走")
        if spec["style"]["background_alpha"] < 1 and out.suffix.lower() != ".mov":
            raise ValueError("半透明／透明底出的是带透明通道的 .mov，文件名请改成 .mov")
        final, out = out, out.parent / f"{out.stem}_导航文件"
    out.mkdir(parents=True, exist_ok=False)
    snapshot = {**project, "source": {**project["source"], "subtitles": spec["source_path"]}, "style": spec["style"]}
    write(out / "project.json", snapshot)
    pngs(spec, out)
    fps = float(Fraction(spec["fps"]))
    lines = ["ffconcat version 1.0"]
    # Generated ASCII aliases avoid concat quoting issues with user text and paths.
    pieces = spec.get("pieces") or [dict(a=r["frame_start"], b=r["frame_end"], image=r["image"]) for r in spec["rows"]]      # 聚焦放大时按画面不变的段，等比例时按板块
    for k, piece in enumerate(pieces, 1):
        alias = f"frame-{k:03}.png"
        shutil.copyfile(out / piece["image"], out / alias)
        lines.extend([f"file '{alias}'", f"option framerate {spec['fps']}", f"duration {(piece['b']-piece['a'])/fps:.12f}"])
    lines.append(f"file 'frame-{len(pieces):03}.png'")
    lines.append(f"option framerate {spec['fps']}")
    (out / "frames.txt").write_text("\n".join(lines), encoding="utf-8")
    s, w, h, count = spec["style"], spec["width"], spec["height"], spec["frames"]
    margin = round(w*s["margin_ratio"])
    tw = w-2*margin
    th = max(2, round(w*s["track_height_ratio"]))
    ty = h-round(w*s["track_bottom_ratio"])-th
    gap = max(2, round(w*s["gap_ratio"]))
    # At most one command per pixel; long videos stay inexpensive to encode.
    commands = {}
    for fill in range(1, tw+1):
        f = math.ceil(fill/tw*(count-1))
        commands[f] = fill
    (out / "progress.txt").write_text("\n".join(f"{f/fps:.12f} drawbox@progress w {fill};" for f, fill in sorted(commands.items())), encoding="utf-8")
    alpha = s["background_alpha"] < 1      # 半透明／透明底：全程带透明通道，出 ProRes 4444 的 .mov；不透明还是老样子的 mp4
    hole = f"{s['background'].replace('#', '0x')}@{s['background_alpha']}:replace=1" if alpha else s["background"]      # 段间小缝填回底的颜色（透明底要连透明度一起填回，不能被盖成实色）
    filters = [f"fps={spec['fps']}:start_time=0:round=near", "format=rgba" if alpha else "format=rgb24"]
    extra = []
    if spec["chapters"]:
        # 短标签样式（2026-11-30 新样式）：灰条、播完的蓝段、标签都已画在图里；这里只画正在播那一章的红色进度和进度头的小圆点
        u = spec["unit"]
        ty, th = rise(s, u, h)[0], max(2, round(u*s["track_height_ratio"]))
        margin, tw, gap, edges = bar(s, w, u, count, spec["chapters"])
        cmds, last_cmd = [], None
        focus = spec.get("pieces")
        at = {f: p for p in focus for f in range(p["a"], p["b"])} if focus else None
        for f in range(count):      # 每帧算进度头在哪；只在 x、宽有变化时发命令
            if focus:      # 聚焦放大：正在讲那章当前的位置和宽度按这一帧所在的段取
                p = at[f]
                cx, cw = p["segs"][p["now"]]
                head = focus_head(spec, p, f)[0]
            else:
                c = next(c for c in spec["chapters"] if c["frame_start"] <= f < c["frame_end"] or c is spec["chapters"][-1])
                cx, cw, head = c["x"], c["w"], round(margin + tw*f/(count-1))
            x0 = cx + th//2      # 左头的红圆头已画在图里，矩形从圆心接着画，右头被小圆点盖住
            fw = min(head, cx+cw) - x0
            cmd = (x0, fw) if fw > 0 else (-th-10, 1)      # drawbox 的宽写 0 会变成整幅宽，没进度时挪到画外
            if cmd != last_cmd:
                cmds.append(f"{f/fps:.12f} drawbox@progress x {cmd[0]}, drawbox@progress w {cmd[1]};")
                last_cmd = cmd
        (out / "progress.txt").write_text("\n".join(cmds), encoding="utf-8")
        filters += ["sendcmd=f=progress.txt", f"drawbox@progress=x={-th-10}:y={ty}:w=1:h={th}:color={s['caret']}:t=fill"]
        d = dot_size(s, u); g = max(2, round(d*0.25))
        if ty+th//2-d//2-g < 0:
            raise ValueError("进度头小圆点放不下：导航高度不够")
        # 帧号用 round(t×帧率) 算，不用 overlay 的 n：ffmpeg 9 里 n 从 1 数起，圆点会领先一帧；+0.5 让 overlay 取整变成四舍五入
        if focus:      # 聚焦放大：圆点 x 按段分段写成一个表达式（每帧只有一项不为 0），和红色进度用同一个算式（focus_head）
            terms = []
            for p in focus:
                c, (cx, cw) = spec["chapters"][p["now"]], p["segs"][p["now"]]
                n, off = c["frame_end"]-c["frame_start"]-1, focus_head(spec, p, p["a"])[1]
                if p["b"]-p["a"] == 1 or n <= 0:
                    terms += [f"eq(ld(0),{f})*{focus_head(spec, p, f)[0]-off}" for f in range(p["a"], p["b"])]
                else:
                    terms.append(f"between(ld(0),{p['a']},{p['b']-1})*floor({cx-off}+{cw}*(ld(0)-{c['frame_start']})/{n}+0.5)")
            def total(t):      # 两两加括号求和：ffmpeg 表达式一长串 a+b+c… 超过约 100 项会报错，平衡成树就只有 log 层
                return t[0] if len(t) == 1 else f"({total(t[:len(t)//2])}+{total(t[len(t)//2:])})"
            dot_x = f"st(0,round(t*{spec['fps']}));" + total(terms)
        else:
            dot_x = f"{margin-d//2-g}+{tw}*round(t*{spec['fps']})/{count-1}+0.5"
        overlay_ = f"overlay=format=rgb:x='{dot_x}':y={ty+th//2-d//2-g}"
        disc(out / "dot.png", d, g, s["dot"])
        extra = ["-loop", "1", "-framerate", spec["fps"], "-i", "dot.png"]
        graph = "[0:v]" + ",".join(filters) + f"[base];[base][1:v]{overlay_},format={'yuva444p10le' if alpha else 'yuv420p'}[v]"
        (out / "filters.txt").write_text(graph, encoding="utf-8")
        graph_args = ["-filter_complex", graph, "-map", "[v]"]
    else:
        filters += [f"drawbox=x={margin}:y={ty}:w={tw}:h={th}:color={s['track']}:t=fill",
                    "sendcmd=f=progress.txt",
                    f"drawbox@progress=x={margin}:y={ty}:w=1:h={th}:color={s['progress']}:t=fill"]
        chapter = spec["rows"][0]["chapter"]
        for row in spec["rows"][1:]:
            if row["chapter"] != chapter:
                x = margin+round(tw*row["frame_start"]/count)-gap//2
                filters.append(f"drawbox=x={x}:y={ty}:w={gap}:h={th}:color={s['background']}:t=fill")
                chapter = row["chapter"]
        filters.append("format=yuv420p")
        (out / "filters.txt").write_text(",".join(filters), encoding="utf-8")
        graph_args = ["-vf", (out / "filters.txt").read_text(encoding="utf-8")]
    filename = final.name if final else ("navigation-full.mov" if alpha else "navigation-full.mp4")
    codec = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-alpha_bits", "16", "-vendor", "apl0"] if alpha else \
            ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    cmd = [ff, "-hide_banner", "-nostdin", "-n", "-f", "concat", "-safe", "0", "-i", "frames.txt", *extra,
           *graph_args, "-frames:v", str(count), "-fps_mode", "passthrough", "-an", *codec, filename]
    with (out / "encode.log").open("w") as log:
        subprocess.run(cmd, cwd=out, stdout=log, stderr=log, check=True)
    # Full decode, independent of encode success; count frames and inspect stream metadata.
    checked = subprocess.run([ff, "-hide_banner", "-v", "info", "-xerror", "-i", str(out / filename), "-map", "0:v:0", "-an", "-progress", "pipe:1", "-f", "null", "-"], capture_output=True, text=True, check=True)
    counts = re.findall(r"^frame=(\d+)", checked.stdout, re.M)
    if not counts or int(counts[-1]) != count:
        raise ValueError("完整解码帧数与计划不一致")
    write(out / "validation.json", {"decoded_frames": int(counts[-1]), "expected_frames": count,
          "fps": spec["fps"], "duration": count/fps, "dimensions": [w, h], "placement": spec["placement"],
          "end": spec["end"], "source_sha256": spec["source_sha256"], "warnings": spec["warnings"],
          "visual_review_required": True, "wording_confirmed": not note, "file": filename, "background_mode": s["background_mode"], "alpha": alpha})
    write(out / "timeline.json", spec["rows"])
    table = ["# 时间轴与字幕定位", "", "时间为原片绝对时间；结束时间不包含该帧。字幕按起始时间归属，保留原文。", "", "| 编号 | 标题／问题 | 开始 | 结束 | 第一条字幕 | 最后一条字幕 |", "|---|---|---|---|---|---|"]
    def cell(v):
        return str(v).replace("|", "\\|").replace("\n", "<br>")
    for r in spec["rows"]:
        table.append("| " + " | ".join(map(cell, [r["index"], r["title"]+"／"+r["question"], stamp(spec["placement"]+r["frame_start"]/fps), stamp(spec["placement"]+r["frame_end"]/fps), r["first_subtitle"]["text"] if r["first_subtitle"] else "无对白；见画面依据", r["last_subtitle"]["text"] if r["last_subtitle"] else "无对白；见画面依据"])) + " |")
    (out / "时间轴.md").write_text("\n".join(table), encoding="utf-8")
    (out / "使用说明.md").write_text(f"# 导航视频使用说明\n\n导入 {filename}{'（带透明通道，底是半透明／透明的）' if alpha else ''}，从原视频 {stamp(spec['placement'])} 放置，到 {stamp(spec['end'])} 结束。\n\n正常速度，无音轨，尺寸 {w} × {h}，帧率 {spec['fps']}，时长 {count/fps:.6f} 秒。\n\n目标画布 {project['target']['width']} × {project['target']['height']}；保持原尺寸，顶部水平居中，不要拉伸成全画幅。前后未覆盖区间无导航。\n\nproject.json 保存此次参数快照。修改原片剪辑或字幕后必须重新核对时间轴。图片是文字层，动态进度条位于导航视频中。\n", encoding="utf-8")
    if final:
        shutil.move(str(out / filename), str(final))
    print(json.dumps({"output": str(final or out), "frames": count, "duration": count/fps}, ensure_ascii=False))

def doctor():
    """Report capabilities without installing packages or reading credentials."""
    import importlib.util
    report = {"python": sys.version.split()[0], "platform": sys.platform,
              "swift": shutil.which("swift"), "pillow": importlib.util.find_spec("PIL") is not None}
    for name in ("ffmpeg", "ffprobe"):
        try:
            path = executable(name)
            result = subprocess.run([path, "-version"], capture_output=True, text=True, check=True)
            report[name] = {"path": path, "version": result.stdout.splitlines()[0]}
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            report[name] = {"error": str(exc)}
    if "error" not in report["ffmpeg"]:
        path = report["ffmpeg"]["path"]
        enc = subprocess.check_output([path, "-hide_banner", "-encoders"], text=True, stderr=subprocess.DEVNULL)
        filters = subprocess.check_output([path, "-hide_banner", "-filters"], text=True, stderr=subprocess.DEVNULL)
        report["libx264"] = "libx264" in enc
        report["required_filters"] = {name: name in filters for name in ("sendcmd", "drawbox", "aresample")}
    return report

def extract_audio(video, output, segment_seconds=900):
    """Produce PCM segments with sample-exact offsets on the source playback timeline."""
    if segment_seconds <= 0 or not math.isfinite(segment_seconds):
        raise ValueError("分段时长必须为正有限秒数")
    video, out = Path(video).resolve(), Path(output).resolve()
    metadata = probe(video)
    if not any(s.get("codec_type") == "audio" for s in metadata["streams"]):
        raise ValueError("视频没有音轨：需要画面分析或用户提供定位，不能虚构转写")
    out.mkdir(parents=True, exist_ok=False)
    wav = out / "timeline.wav"
    cmd = [executable("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-n",
           "-copyts", "-start_at_zero", "-i", str(video), "-map", "0:a:0",
           "-af", "aresample=16000:async=1:first_pts=0", "-ac", "1", "-c:a", "pcm_s16le", str(wav)]
    subprocess.run(cmd, check=True)
    segments = []
    with wave.open(str(wav), "rb") as src:
        rate = src.getframerate()
        chunk = max(1, round(segment_seconds * rate))
        offset = 0
        while offset < src.getnframes():
            count = min(chunk, src.getnframes() - offset)
            filename = f"segment-{len(segments)+1:03}.wav"
            with wave.open(str(out / filename), "wb") as target:
                target.setparams(src.getparams())
                target.writeframes(src.readframes(count))
            segments.append({"audio": filename, "subtitles": filename.replace(".wav", ".srt"),
                             "offset_samples": offset, "samples": count, "offset_seconds": offset / rate,
                             "duration_seconds": count / rate, "sha256": digest(out / filename)})
            offset += count
    manifest = {"source_video": str(video), "source_size": video.stat().st_size,
                "source_mtime_ns": video.stat().st_mtime_ns, "probe": metadata,
                "sample_rate": rate, "decoded_duration": offset / rate, "segments": segments,
                "timeline_basis": "source playback start=0; original timestamps, gaps and audio delay preserved as PCM"}
    write(out / "audio-manifest.json", manifest)
    return manifest

def merge_subtitles(manifest_path, output):
    manifest_path, output = Path(manifest_path).resolve(), Path(output)
    manifest = read(manifest_path)
    entries = []
    cursor = 0
    rate = manifest["sample_rate"]
    if type(rate) is not int or rate <= 0:
        raise ValueError("非法 sample_rate")
    for segment in manifest["segments"]:
        if segment["offset_samples"] != cursor or type(segment["samples"]) is not int or segment["samples"] <= 0:
            raise ValueError("音频分段必须连续且样本数为正整数")
        audio = manifest_path.parent / segment["audio"]
        if digest(audio) != segment["sha256"]:
            raise ValueError("音频分段已变化，需重新转写")
        srt = manifest_path.parent / segment["subtitles"]
        # An empty file explicitly records a segment with no recognized speech.
        rows, warnings = subtitles(srt) if srt.read_text(encoding="utf-8-sig").strip() else ([], [])
        if warnings:
            raise ValueError("分段字幕有顺序或重叠异常，请先核对：" + "; ".join(warnings))
        if rows and max(r["end"] for r in rows) > segment["samples"] / rate + 0.05:
            raise ValueError("分段字幕超出音频时长；核对转写引擎时间基准")
        for row in rows:
            entries.append({**row, "start": row["start"] + cursor / rate,
                            "end": row["end"] + cursor / rate})
        cursor += segment["samples"]
    if not entries:
        raise ValueError("没有识别到对白，使用实际画面证据分析，不生成虚假字幕")
    text = "\n\n".join(f"{i}\n{stamp(r['start']).replace('.', ',')} --> {stamp(r['end']).replace('.', ',')}\n{r['text']}" for i, r in enumerate(entries, 1)) + "\n"
    with output.open("x", encoding="utf-8") as f:
        f.write(text)
    return {"output": str(output), "entries": len(entries), "duration": cursor / rate}


def render_slot(what):
    """后台 AI 里出导航条过渲染闸门（THINKCUT_RENDER_GATE 指着 bin/render_gate.py，2026-12-01 子任务并行）；别处什么也不做。"""
    import contextlib
    import importlib.util
    g = os.environ.get("THINKCUT_RENDER_GATE")
    if not g or not Path(g).is_file(): return contextlib.nullcontext()
    spec = importlib.util.spec_from_file_location("render_gate", g); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.slot(what)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    p = sub.add_parser("extract-audio"); p.add_argument("video"); p.add_argument("output"); p.add_argument("--segment-seconds", type=float, default=900)
    p = sub.add_parser("merge-subtitles"); p.add_argument("manifest"); p.add_argument("output")
    p = sub.add_parser("prepare"); p.add_argument("srt"); p.add_argument("output")
    p = sub.add_parser("probe"); p.add_argument("video"); p.add_argument("--ffprobe")
    p = sub.add_parser("validate"); p.add_argument("project")
    p = sub.add_parser("outline"); p.add_argument("project")
    p = sub.add_parser("confirm"); p.add_argument("project")
    p = sub.add_parser("render"); p.add_argument("project"); p.add_argument("output"); p.add_argument("--ffmpeg")
    p = sub.add_parser("preset-show"); p.add_argument("--name")
    p = sub.add_parser("preset-save"); p.add_argument("name"); p.add_argument("style"); p.add_argument("--default", action="store_true")
    args = parser.parse_args()
    if args.command == "doctor":
        print(json.dumps(doctor(), ensure_ascii=False, indent=2))
    elif args.command == "extract-audio":
        print(json.dumps(extract_audio(args.video, args.output, args.segment_seconds), ensure_ascii=False, indent=2))
    elif args.command == "merge-subtitles":
        print(json.dumps(merge_subtitles(args.manifest, args.output), ensure_ascii=False, indent=2))
    elif args.command == "prepare":
        rows, warnings = subtitles(args.srt)
        write(args.output, {"source": {"subtitles": str(Path(args.srt).resolve()), "sha256": digest(args.srt)}, "entries": rows, "warnings": warnings})
    elif args.command == "probe":
        print(json.dumps(probe(args.video, args.ffprobe), ensure_ascii=False, indent=2))
    elif args.command == "validate":
        project = read(args.project)
        note = legacy_caret_note(project)
        if note: print(note, file=sys.stderr)
        print(json.dumps(validate(project, Path(args.project).resolve().parent), ensure_ascii=False, indent=2))
    elif args.command == "outline":
        print(json.dumps(outline(args.project), ensure_ascii=False, indent=2))
    elif args.command == "confirm":
        print(json.dumps(confirm(args.project), ensure_ascii=False, indent=2))
    elif args.command == "render":
        note = legacy_caret_note(read(args.project))
        if note: print(note, file=sys.stderr)
        with render_slot('导航条 render'): render(args.project, args.output, args.ffmpeg)
    elif args.command == "preset-show":
        print(json.dumps(preset(args.name), ensure_ascii=False, indent=2))
    else:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.name):
            raise ValueError("预设名无效")
        style = read(args.style)
        allowed = set(read(ROOT / "assets/blue.json")) | {"font_title_path", "font_question_path", "font_title_index", "font_question_index"}
        if not set(style) <= allowed:
            raise ValueError("样式预设不能包含画布、帧率、时间轴或其他项目字段")
        if args.default and (CONFIG / "config.json").exists():
            raise ValueError("默认配置已存在；请保留旧版本后显式更新，不覆盖")
        target = CONFIG / "presets"
        target.mkdir(parents=True, exist_ok=True)
        write(target / (args.name + ".json"), style)
        if args.default:
            config = CONFIG / "config.json"
            # Keep existing defaults; explicit new names never silently replace them.
            write(config, {"default_preset": args.name})

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bin")); import thinkcut_broker; thinkcut_broker.hook(__file__)      # noqa: E402  后台 AI：出片、存预设交给审片台代办（2026-11-28）
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError, ImportError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
