<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
  <img alt="ThinkCut 0.3.38 命令行示例，读取文稿标题和口播正文，再排出三种比例的封面" src="docs/images/hero-light.png" width="100%">
</picture>

[English](README.en.md) · [安装](#安装) · [试跑封面](#试跑封面) · [更新说明](RELEASE_NOTES.md) · [非商用许可](LICENSE.md)

**你来想，AI 来剪。** 在 Mac 上用 Claude Code 或 Codex 改稿、剪口播、配画面。ThinkCut 把这些改动放进达芬奇时间线。你看完片子，直接在对话里说哪里要改。

安装卡住了，或是剪出来的效果不对？**[加入 ThinkCut 答疑社群](https://bcngymzb5dmh.feishu.cn/docx/GtoKdDDY5oxFIQxlraWcWd1jnxf)**，说说你遇到的问题。

> **从 0.3.27 升级**　0.3.38 已移除独立 Mac 应用和网页审片台。请在 Claude Code 或 Codex 里打开项目，按下文重新链接技能。原来的界面和操作说明保留在 [0.3.27 版](https://github.com/devinwu2012/thinkcut/tree/v0.3.27)。

## 一条片子怎么剪

把定稿和素材交给 AI，告诉它先做一版。它会整理素材、挑选重录片段、校对字幕、配实拍和动画，交给你一条达芬奇审核时间线，另附封面和发布文案。缺素材时用到的占位图或机器配音会单独说明。

看完初剪，你可以这样说。

> 讲到抽屉那句，用第二遍录的声音。画面换成拉开抽屉的实拍，按图纸标出深度。其他镜头别动。

补录之后，字幕跟着时间线上实际使用的片段走。你可以给整条片子指定视觉参考，也可以只改一个镜头的模型、动画或实拍标注。

**整片导出由你确认。** 看过时间线、在对话里明确同意后，AI 才能用你的原话执行 4K 导出。ThinkCut 可以把成片和文案存为蚁小二草稿，正式发布由你在客户端里完成。

| 想做的事 | 技能说明 |
|---|---|
| 建项目、整理素材、归档达芬奇工程 | [thinkcut-project](projects/skills/thinkcut-project/SKILL.md) |
| 剪口播、配画面、做字幕和章节导航、审片导出 | [thinkcut-edit](studio/skill/thinkcut-edit/SKILL.md) |
| 选封面方向、用同一组图排出不同尺寸 | [thinkcut-cover](cover/skill/thinkcut-cover/SKILL.md) |
| 整理各平台标题、上传草稿 | [thinkcut-upload](projects/skills/thinkcut-upload/SKILL.md) |
| 复盘、整理下次剪片要沿用的偏好 | [thinkcut-feedback](studio/skill/thinkcut-feedback/SKILL.md) |

## 试跑封面

下图是 0.3.38 用仓库里的「水电四宫格」样例实际排出的三版封面，从左到右是 3:4、4:3 和 16:9。

![四幅插画在竖版和两种横版中重新排版，16:9 版把标题移到了插画左侧](docs/images/covers-0.3.38.jpg)

在 Mac 上装好 [Python 基础依赖](requirements/base.txt) 后，从仓库根目录运行。这个示例读取现有底图，无需生图、达芬奇或语音服务。

```bash
demo=$(mktemp -d)
cp -R cover/samples/水电四宫格 "$demo/_制作文件"
python3 cover/skill/thinkcut-cover/scripts/thinkcut_cover.py render "$demo" --ratios all
open "$demo/总览.jpg"
```

## 安装

**目前还不能一键安装。** 完整剪辑流程只在作者的环境里验证过。仓库不含语音对齐和抠像模型、达芬奇连接环境、音效库或个人配置。先试封面可以跳过这些。

在 macOS 上准备 Xcode 命令行工具、Python、Homebrew 和自己的 Claude Code 或 Codex 账号。在仓库根目录运行以下命令。

```bash
python3 -m pip install --user -r requirements/base.txt
bash bin/setup_mac.sh --links
```

第二行把五个技能链接到 `~/.claude/skills` 和 `~/.codex/skills`。从旧版升级时，先保留原项目和配置，在新目录运行这一步。不要把旧的审片台程序当成新版入口。

剪片还需要 **DaVinci Resolve Studio**、带 zscale 的 ffmpeg、Node.js 22+ 和 Chrome。用下面的命令查看还缺什么。

```bash
python3 studio/skill/thinkcut-edit/scripts/thinkcut_edit.py doctor
bash core/bin/setup_mac.sh --check
```

- 转写口播使用豆包语音。运行 `python3 core/bin/doubao_credentials.py` 在本机配置密钥。音频会交给语音服务处理，可能产生费用。
- 语音对齐、抠像和连接达芬奇的依赖版本见 [requirements](requirements/)。这些清单不包含模型和完整运行环境。完整安装脚本需要事先准备好 `环境/`。
- 需要时再装 Blender 或 HyperFrames。生成封面底图和占位图会调用 Codex。字幕特效字体用 `bash bin/fetch_fonts.sh` 下载。
- 用 `python3 bin/thinkcut_config.py new 你的名字` 建立自己的创作者配置。上传草稿还需安装蚁小二 CLI，见[上传说明](projects/skills/thinkcut-upload/SKILL.md)。不要把密钥发给 AI。

[给 AI 的入口](AGENTS.md) · [参与开发和离线测试](CONTRIBUTING.md) · [安全反馈](SECURITY.md) · [第三方组件](THIRD_PARTY_NOTICES.md)

本项目采用 [PolyForm Noncommercial 1.0.0](LICENSE.md)，商业用途需另行取得作者授权。
