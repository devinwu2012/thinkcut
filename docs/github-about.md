# GitHub 仓库 About 设置

公开仓库 `devinwu2012/thinkcut` 右上角 About 的文案。由维护者用 `gh repo edit` 设置（介绍会话只写这一页，不直接改 GitHub）。改了这里要同步到 GitHub。

## 简介（Description）

GitHub 的简介只有一栏，中英写在一起（上限 350）：

```text
口播视频剪辑工具。在 Mac 上用 Claude Code 或 Codex 改稿、剪口播、配画面，在达芬奇里看片，确认后导出 4K。如果你对 AI 获客、AI 提效、商业内容感兴趣，欢迎加入我的 AI 答疑群。 Edit talking-head videos on macOS with Claude Code or Codex. Review the cut in DaVinci Resolve Studio and approve the 4K export.
```

只要一种语言时：

- 中文：`口播视频剪辑工具。在 Mac 上用 Claude Code 或 Codex 改稿、剪口播、配画面，在达芬奇里看片，确认后导出 4K。如果你对 AI 获客、AI 提效、商业内容感兴趣，欢迎加入我的 AI 答疑群。`
- English: `Edit talking-head videos on macOS with Claude Code or Codex. Review the cut in DaVinci Resolve Studio and approve the 4K export.`

## 主页链接（Website）

[我的 AI 答疑群](https://bcngymzb5dmh.feishu.cn/docx/GtoKdDDY5oxFIQxlraWcWd1jnxf)

## Topics（10 个）

```text
video-editing, davinci-resolve, claude-code, codex, ai-agent, macos, talking-head, video-automation, subtitles, chinese
```

都是小写、连字符，GitHub 上已有人用的常见词。

## 其它勾选

- Releases：勾上（每个版本的说明在 `docs/releases/`）。
- Packages、Deployments、Environments：不勾（没有）。
- Social preview（仓库设置 → General → Social preview）：上传 `docs/images/hero-light.png`（2560×1280，2:1，GitHub 建议 1280×640 以上）。这一项只能在网页上传，`gh` 改不了。

## 设置命令（给维护者）

```bash
gh repo edit devinwu2012/thinkcut --description "口播视频剪辑工具。在 Mac 上用 Claude Code 或 Codex 改稿、剪口播、配画面，在达芬奇里看片，确认后导出 4K。如果你对 AI 获客、AI 提效、商业内容感兴趣，欢迎加入我的 AI 答疑群。 Edit talking-head videos on macOS with Claude Code or Codex. Review the cut in DaVinci Resolve Studio and approve the 4K export." --homepage "https://bcngymzb5dmh.feishu.cn/docx/GtoKdDDY5oxFIQxlraWcWd1jnxf" --add-topic video-editing --add-topic davinci-resolve --add-topic claude-code --add-topic codex --add-topic ai-agent --add-topic macos --add-topic talking-head --add-topic video-automation --add-topic subtitles --add-topic chinese
```
