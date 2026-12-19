# 运行与项目格式

## 依赖

Python 3.9+、FFmpeg（含 libx264、sendcmd、drawbox）和 ffprobe。macOS 用 Swift/AppKit 和系统 PingFang 渲染；其他平台用 Pillow，并在样式里给出两种字重的字体路径（`font_title_path`、`font_question_path`，TTC 另给 index）。字体不随 Skill 分发，字体覆盖范围与许可由使用者核对，交付前必须看实际图确认无缺字。脚本不自动联网安装；安装依赖遵循当前环境授权。探测不可用时可用用户明确提供的最终参数，不能伪造探测结果。

## 命令

从 Skill 目录运行（其他目录用脚本绝对路径）：

```bash
python3 scripts/navigation.py doctor
python3 scripts/navigation.py preset-show
python3 scripts/navigation.py probe input.mp4
python3 scripts/navigation.py prepare input.srt prepared.json
python3 scripts/navigation.py validate project.json
python3 scripts/navigation.py outline project.json
python3 scripts/navigation.py confirm project.json
python3 scripts/navigation.py render project.json output-v1      # 也可直接给 xxx.mov／xxx.mp4
python3 scripts/navigation.py preset-save my-blue style.json [--default]
```

各命令拒绝覆盖已有输出；`render` 每次用新目录。默认预设已存在时，先把旧 `config.json` 另存版本再改默认。

## project.json

标准项目用 `thinkcut_edit.py nav-draft` 生成。手写时（SHA 从 `prepare` 输出的 `source.sha256` 复制；秒值是原片绝对时间，结束不含端点）：

```json
{
  "schema_version": 1,
  "source": {"subtitles": "input.srt", "sha256": "从 prepare 输出取得的真实 SHA256"},
  "target": {"width": 1920, "height": 2560, "nav_height": 280, "fps": "30000/1001"},
  "duration": 60,
  "coverage": [5, 60],
  "subtitle_warnings_reviewed": false,
  "segments": [
    {"chapter": "c1", "title": "第一件：卫生间通风排味", "label": "通风排味", "question": "换气扇为什么排不掉味", "start": 5, "end": 20},
    {"chapter": "c2", "title": "第二件：地漏", "label": "地漏", "question": "", "start": 20, "end": 60}
  ]
}
```

- 继续旧项目时必须核对 `source` 里记录的原片版本（`source.video`、大小、mtime），变了先重核时间再更新快照。
- 帧率用精确分数字符串；29.97 素材先确认是否为 `30000/1001`，不要把小数自动等同该分数。
- 宽高须为正偶数；奇数画布要说明编码约束和裁切/补边策略，不能悄悄改变用户输出尺寸。
- 一条字幕按开始时刻归属板块，时间表写「第一条/最后一条字幕」，不声称是完整句子。边界跨字幕时查看上下文确认，不能修改原文。
- 字幕警告经人工/Agent 核对后才设 `subtitle_warnings_reviewed: true`，不要为了运行而设。
- 没有对白的板块要 `visual_evidence: [{"time": 12.5, "note": "实际看到的操作或场景"}]`；整片无对白时 `source: {}` 也可，另记原视频路径、大小与 mtime。不得为通过校验伪造画面依据。

## 样式

有板块写了 `label` 就是短标签样式（每个大章节第一个板块都要有 `label`，可为空字符串）；没有就是旧的两行文字样式。各参数的含义和默认值看 `assets/blue.json` 和 `scripts/navigation.py` 里的注释。要你选的几项：

- `layout`：`focus`（聚焦放大，新片子默认，`nav-draft` 写入）／`proportional`（按时长等比例，不写就是它，老项目保持不变）。`focus` 下的 `segment` 默认 `duration`（段长按时长）；老的 focus 稿要原样就写 `"segment": "fill"`。
- `background_mode`：`opaque` 不透明黑底（不写就是它）／`dim` 半透明深色底（新片子默认）／`clear` 完全透明底。**`clear` 在亮色画面上白字几乎看不清**，只适合画面稳定偏暗的片子，用之前在片子最亮的画面上抽帧看。半透明／透明底只支持短标签样式，出带透明通道的 `.mov`。改细项请另存成新的 style 预设。
- 字多时标签自动横向压窄（下限 `label_squeeze_min`），压到下限还放不下 `validate` 才报错并给出最多几个字，换短词。

## 产物与检查

产物有导航条成片、`project.json`、`timeline.json`、`时间轴.md`、`使用说明.md`、`validation.json` 等。脚本完整解码检查帧数；Agent 另外用 ffprobe 核对尺寸、帧率、无音轨，按帧号抽帧核对最长文字、每个章节边界前后及首尾进度。`validation.json` 的 `visual_review_required` 表示还要视觉检查，编码成功不能代替。

预览只在用户需要时额外生成并明确标为预览；交付主链接始终是正常速度完整版。适配画面要把条带放到最终画布里检查，不能只孤立看导航图。

使用外部转写时记录服务或模型、语言、时间基准和上传授权（不记凭证）；命令见 [转写与时间映射](transcription.md)。
