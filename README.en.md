<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
  <img alt="ThinkCut 0.3.38 command output from a sample project, reading the script and rendering three cover layouts" src="docs/images/hero-light.png" width="100%">
</picture>

[中文](README.md) · [Setup](#setup) · [Try the cover demo](#try-the-cover-demo) · [Release notes](RELEASE_NOTES.md) · [License](LICENSE.md)

**You think. AI cuts.** Work with Claude Code or Codex on your Mac to revise a script, cut a talking-head video and add B-roll. ThinkCut puts the result on a DaVinci Resolve timeline. Watch it there and request changes in chat.

If you’re interested in using AI to attract customers, working more efficiently with AI, or creating content for your business, **[join my AI Q&A group](https://bcngymzb5dmh.feishu.cn/docx/GtoKdDDY5oxFIQxlraWcWd1jnxf)**.

> **Upgrading from 0.3.27?** Version 0.3.38 removes the standalone Mac app and browser review desk. Link the skills from your new checkout and work in Claude Code or Codex. The [previous release](https://github.com/devinwu2012/thinkcut/tree/v0.3.27) retains the old interface and instructions.

## Editing a video

Give the assistant your script and recordings. It organizes the footage, selects takes, checks subtitles, adds B-roll and animation, and prepares a review timeline, covers and publishing copy. It flags any placeholder images or synthetic speech used for missing material.

After watching the first cut, you can ask for a specific edit.

> Use the audio from the second take for the line about the drawer. Show it sliding open and label its depth using the measurement on the drawing. Leave the other shots alone.

Subtitles follow the actual clips after retakes. Set a visual reference for the whole video or revise the 3D model, animation or overlay in a single shot.

**You approve the full export.** After reviewing the timeline, confirm the 4K export in chat. The assistant passes your exact words to the export command. ThinkCut can save a draft in Yixiaoer. You publish it from the client.

| Task | Skill |
|---|---|
| Set up projects, organize footage and archive Resolve projects | [thinkcut-project](projects/skills/thinkcut-project/SKILL.md) |
| Cut speech, add visuals, subtitles and chapter navigation, review and export | [thinkcut-edit](studio/skill/thinkcut-edit/SKILL.md) |
| Choose a cover and adapt it to multiple aspect ratios | [thinkcut-cover](cover/skill/thinkcut-cover/SKILL.md) |
| Prepare platform titles and upload drafts | [thinkcut-upload](projects/skills/thinkcut-upload/SKILL.md) |
| Review feedback and save preferences for future edits | [thinkcut-feedback](studio/skill/thinkcut-feedback/SKILL.md) |

## Try the cover demo

ThinkCut 0.3.38 rendered these 3:4, 4:3 and 16:9 covers from the same bundled illustrations.

![The widescreen layout moves the title to the left of the illustrations](docs/images/covers-0.3.38.jpg)

Install the [base Python packages](requirements/base.txt) on macOS and run this from the repository root. The demo uses existing artwork and needs no AI service or Resolve installation.

```bash
demo=$(mktemp -d)
cp -R cover/samples/水电四宫格 "$demo/_制作文件"
python3 cover/skill/thinkcut-cover/scripts/thinkcut_cover.py render "$demo" --ratios all
open "$demo/总览.jpg"
```

## Setup

**Setup is still manual.** The full editing workflow has only been tested in the author's environment. Models, the Resolve connector runtime, sound effects and personal profiles are not included. The skills and CLI output are primarily in Chinese.

Prepare Xcode Command Line Tools, Python, Homebrew and your own Claude Code or Codex account. From the repository root, run the following commands.

```bash
python3 -m pip install --user -r requirements/base.txt
bash bin/setup_mac.sh --links
```

The second command links five skills into both `~/.claude/skills` and `~/.codex/skills`. When upgrading, keep your projects and profiles and run this command from the new checkout.

For editing, prepare **DaVinci Resolve Studio**, ffmpeg with zscale, Node.js 22+ and Chrome. Check the remaining dependencies with these commands.

```bash
python3 studio/skill/thinkcut-edit/scripts/thinkcut_edit.py doctor
bash core/bin/setup_mac.sh --check
```

- Transcription sends audio to Doubao Speech and may incur charges. Configure its key locally with `python3 core/bin/doubao_credentials.py`.
- [Version lists](requirements/) cover alignment, matting and Resolve integration. They do not supply the models or complete runtimes. The full setup script expects a prebuilt `环境/` directory.
- Install Blender or HyperFrames as needed. Generating new artwork or placeholders uses Codex. Run `bash bin/fetch_fonts.sh` for text effect fonts.
- Create a creator profile with `python3 bin/thinkcut_config.py new MyProfile`. For drafts, see [Yixiaoer setup](projects/skills/thinkcut-upload/SKILL.md). Keep keys out of chat.

[Agent guide](AGENTS.md) · [Contributing and tests](CONTRIBUTING.md) · [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Licensed under [PolyForm Noncommercial 1.0.0](LICENSE.md). Commercial use requires separate authorization from the author.
