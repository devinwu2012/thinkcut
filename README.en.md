# ThinkCut · 思刻

**You think. AI cuts.** Give Claude Code or Codex on your Mac a script and your recordings. ThinkCut assembles a first cut with subtitles, B-roll and animation on a DaVinci Resolve timeline. Watch the cut in Resolve and decide what to change.

[中文](README.md) · [Install the public version](#install) · [User guide](#how-it-works) · [Security](#security) · [Release notes](RELEASE_NOTES.md) · [Noncommercial license](LICENSE.md)

> **This repository contains [the public 0.3.27 release](https://github.com/devinwu2012/thinkcut/releases/tag/v0.3.27)**, where you approve the cut at the review desk. The 0.3.38 workflow below is a preview. **Its code is not yet available here.**

## 0.3.38 preview · Request edits in chat and review in Resolve

Five skills handle project management, editing, covers, draft uploads and feedback. After watching the first cut, describe the change in chat.

> Use the audio from the second take for the line about the drawer. Show it sliding open and label its depth using the measurement on the drawing. Leave the other shots alone.

ThinkCut makes the edits in Resolve and tells you which timeline to open. It also flags missing footage and any placeholders it used.

- **Speech and subtitles** — When you splice in a retake, subtitles follow the clips actually used on the timeline.
- **Visuals** — Set a visual reference for the whole video or revise the 3D model, animation or overlay in one shot.
- **Covers** — Reuse the same source photos in separate 3:4, 4:3 and 16:9 layouts.
- **Export and publishing** — Review the timeline and explicitly approve the full export in chat. ThinkCut can save the video and copy as a draft in Yixiaoer. You press Publish.

## 0.3.27 public release · Review desk guide

The screenshots and instructions below match the code in this repository. Select text to leave comments at the review desk, watch the revised cut in Resolve and click “Finalize” in the review column to approve export.

> [!NOTE]
> Early version, verified only on the author's own machines, and **not a one-step install** (transcription and cutting need a runtime environment you prepare yourself). The full documentation and the interface are in Chinese; this page is the English overview. Read [Current limitations](#current-limitations) first.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
    <img alt="ThinkCut · 思刻: You think. AI cuts. On the right, the review desk's script column, where the AI has proposed two rewrites for you to accept or reject." src="docs/images/hero-light.png" width="880">
  </picture>
</p>

## Why “ThinkCut”: you think, AI cuts

Much of today's AI video editing turns out AI slop: one click, a finished video that looks the part, and no human thinking in it. If AI could really produce, in one click, the video most people want, there would be no need for editing at all — let alone “AI editing”. So I don't believe in 100% AI editing.

What gives a video its value is a person's thinking: what to say, how to cut it, what it should become. That is the **Think**, and it belongs to people.

The actual cutting used to take a team; learning DaVinci Resolve alone could take a year. AI can do that part now. That is the **Cut**, and it goes to the AI.

Until fully automatic editing truly arrives, ThinkCut exists to turn your Think into a Cut faster: once you know what you want, you can make it — no need to learn Resolve first.

## Highlights

**Edit the text, and you've edited the video.** After the AI's first cut, the voice-over becomes a page of text: drag over words to cut them, drag over struck-out words to bring them back. Nothing touches the timeline until you click “Save to Resolve”.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/text-edit-dark.png">
  <img alt="Edit by text: struck-out words on the left are cuts; on the right, the timeline before and after, with those pieces removed." src="docs/images/text-edit-light.png" width="880">
</picture>

**The AI runs on your Mac, on your own subscription.** ThinkCut ships no model and never handles your account or password. Clicking “Submit to AI” starts the Claude Code or Codex you are already signed in to. There is no ThinkCut server and no ThinkCut account.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/local-ai-dark.png">
  <img alt="The AI runs locally: ThinkCut hands your comments to Claude Code or Codex on the same Mac; it runs commands and edits the project the same way it does in your terminal; usage comes from your own subscription." src="docs/images/local-ai-light.png" width="880">
</picture>

**Keys stay private.** API keys for speech recognition (Doubao) and the publishing tool (Yixiaoer) live in the macOS Keychain and are read by ThinkCut's own programs. The AI is told never to print, repeat or write them down (Claude Code also blocks key-reading commands); keys can only be changed in Settings.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/keys-dark.png">
  <img alt="Keys stay private: they live in the Keychain and ThinkCut's own programs read them; the AI does not print or repeat them." src="docs/images/keys-light.png" width="880">
</picture>

## What it does

Each video is a “project”. Five steps from script to video; at each one the AI goes first, and you look, approve, or comment directly on the text. The AI only changes the column you sent it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/steps-dark.png">
  <img alt="Five steps: script, first cut, refine, review, publish — what you do and what the AI does at each; exporting the full video and publishing always need your own click." src="docs/images/steps-light.png" width="880">
</picture>

| Step | You | The AI |
|---|---|---|
| **1 Script** | Create a project on the home page, write or paste the script, select text and comment, accept or reject each suggested rewrite, then “Finalize” | Proposes rewrites (nothing is written until you accept); after you finalize, names the project and tells you where to put footage |
| **2 First cut** | Drag in the voice-over recording and B-roll, click “Start” | Cuts the voice-over, adds B-roll (generated placeholders where footage is missing), animations, text overlays and sound effects, the chapter bar, a review timeline in Resolve, covers, titles/descriptions/tags — in one go, without stopping to ask; uncertain choices are listed as assumptions; uses machine TTS as a placeholder if nothing is recorded yet |
| **3 Refine** | Review each column, approve, pick options, comment; animation and review notes, samples and their subtasks are collected in one “Things” panel on the right | Changes only what you submitted and sends back a new version; self-checks animations and puts them straight on the main timeline for you to watch in Resolve; asks you with option buttons when unsure |
| **4 Review** | Watch the review timeline in Resolve, comment on the full transcript; jump to each fix with “▶ DaVinci” and click “✓ OK”; then “Finalize” (this is the permission to export) | Revises per comment, building a new review timeline each round; after you finalize, exports 4K |
| **5 Publish** | Pick a title per platform, edit description/tags, click “Save as Yixiaoer draft”; **you** press publish in Yixiaoer | Writes per-platform title candidates, description and tags; exports, archives, and saves per-platform drafts — **never publishes** |

## Current limitations

| Works out of the box | Not yet / bring your own |
|---|---|
| Linking the 5 skills to Claude Code / Codex | **Transcription, cutting into Resolve, automatic matting** need a "runtime environment" (Python 3.12, forced-alignment env and model, matting env, the Resolve connector) that the author installed by hand; from-scratch setup is not documented or tested elsewhere |
| Your own creator profile ("IP"), projects, home page, review desk (writing and revising the script with AI), settings, AI chat sidebar | Fonts in `素材库/字体/` and the sound-effect library in `素材库/音效素材/` are not distributed (`bash bin/fetch_fonts.sh` downloads the open-source fonts) |
| Cover layout, building the macOS app | Publishing only supports the Chinese tool “蚁小二” (Yixiaoer) |
| Offline tests | |

## Requirements

A Mac (the author uses Apple silicon; minimum chip and macOS version not yet confirmed), **DaVinci Resolve Studio** (the paid version — the free one lacks the scripting API and voice isolation), **Claude Code or Codex** signed in with your own account, and for cutting, a **Doubao speech** API key (ByteDance Volcano Engine). Also Xcode command line tools, Homebrew, `ffmpeg-full`, the system Python 3.9 with `requirements/base.txt`; optional: Node 22+, Chrome, HyperFrames, Blender. The full table (what each service is for, whether it costs money, where to sign up, what happens without it) is in the [Chinese README](README.md#需要什么).

## Install

```bash
bash bin/setup_mac.sh --links            # link the 5 skills for Claude Code / Codex
python3 studio/skill/thinkcut-edit/scripts/thinkcut_edit.py doctor   # check what's missing
python3 bin/thinkcut_config.py new <name>  # create your own profile ("IP")
bash bin/build_app.sh --install           # optional: build ThinkCut.app (unsigned: right-click → Open the first time)
```

Then open **Settings** (click the AI status at the top right of the home page → “More settings”) to sign in to Claude Code / Codex — a Terminal window runs the official login and you sign in yourself — and paste the Doubao and Yixiaoer keys (stored in the Keychain, never shown or written to files). Never paste a key to the AI. Settings also has an **AI tools** check: which skills, command-line tools and MCP servers each AI can use in the background, what's missing and how to fix it.

Offline tests (also run on GitHub Actions):

```bash
python3 -m pip install --user -r requirements/dev.txt
bash bin/fetch_fonts.sh
python3 bin/test_all.py
```

## How it works

> Screenshots come from a demo project made for this page; light or dark follows your GitHub theme. The interface is in Chinese.

### Home

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/home-dark.png">
  <img alt="Home board: four columns (script, first cut, refine, publish), one card per project with a cover thumbnail and what to do next." src="docs/screenshots/home-light.png" width="880">
</picture>

Every project on a four-column board (or a list). Double-click a card to open its review desk in the same window; ⌘W goes back. Right-click to rename, mark done, or move to the recycle folder — never a permanent delete.

### Review desk

One local page per project, with columns for Script, Voice-over edit, Animation, Review, Cover and Publish. The top bar has one status button (“To review N · AI working N · To submit N”), the Asset library, help, chat and the column's main button. Four states, one color each: to review (blue), to submit (orange), AI working (purple), resolved (green). Only what you click counts — the AI can't approve or finalize for you. Almost everything can be cancelled or undone within a few seconds: unsubmitted notes, OK / Pick clicks, replies, Accept / Reject on script rewrites, “Start production”, queued messages.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/things-dark.png">
  <img alt="The Things panel beside the Review column, filtered to “AI working”: the expanded “Submit to AI: Review” row lists each step the AI took, with a Stop button; below it, the note being fixed, with a “▶ DaVinci” jump button." src="docs/screenshots/things-light.png" width="880">
</picture>

**Things panel.** Notes and samples from the Animation and Review columns, and the subtasks working on them, each become one card in the panel on the right, with the AI's replies and new versions attached; Script, Voice-over, Cover and Publish keep their items in their own column. Filter by To review / AI working / To submit / Resolved, or “Submit all to AI”. Cards with a time show “▶ DaVinci 4:19.9” (and “‹ 1/3 ›” for several places) to jump Resolve to that frame; “✓ OK” moves a card to Resolved. Expand the “AI working” row to see every step, how long since the last activity, and a Stop button. The panel shares the right side with chat (⌘K switches).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/script-dark.png">
  <img alt="Script column: the AI's two suggested rewrites, each shown as original versus revised with Reject and Accept buttons." src="docs/screenshots/script-light.png" width="880">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/talk-edit-dark.png">
  <img alt="Voice-over edit column: video preview on the left, the cut transcript on the right with a deleted phrase struck through." src="docs/screenshots/talk-edit-light.png" width="880">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/review-dark.png">
  <img alt="Review column: a timeline strip split by chapter with note markers, the full transcript by chapter, and an orange underline on a repeated phrase marking a note not yet submitted." src="docs/screenshots/review-light.png" width="880">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/cover-dark.png">
  <img alt="Cover column: a progress bar for the fixed flow (directions → pick one → all ratios → approve → finalize), currently at step 2; below, three 3:4 cover directions side by side, each with a Choose button." src="docs/screenshots/cover-light.png" width="880">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/publish-dark.png">
  <img alt="Publish column: title, a per-platform table (3 title candidates for Xiaohongshu, 2 captions for Douyin and WeChat Channels, each with a reason and length; radio buttons pick one per platform), cover text, and on the right the title each platform will get." src="docs/screenshots/publish-light.png" width="880">
</picture>

Animations are self-checked by the AI and placed on the main timeline; you watch them in Resolve (samples are sent only when you ask to see frames first). Covers: a progress bar at the top shows the fixed flow (3:4 directions → pick one → all ratios → approve the set → finalize) and which button to press next; pick a 3:4 direction, generate all ratios, then approve the set or comment on a single image. Publish: “Start writing” has the AI draft per-platform titles, description and tags in one go; pick or edit a title per platform, and each platform's draft uses its own.

**Asset library.** The top-bar Asset library suggests footage, photos and animations from earlier projects for each sentence of this voice-over, and lets you search them; “Use this” puts the item into the chat box. The AI checks it before placing B-roll, too.

### Working with the AI

Click “Submit to AI” and the desk runs your chosen AI in the background, in the project folder, continuing the project's own session. The status button shows how many things the AI is working on; the Things panel shows each step, with a Stop button. If the AI is offline, your submission is kept and starts once you sign in. You can still work the old way, too: open Claude Code or Codex in this folder, have it read [AGENTS.md](AGENTS.md), and let it wait for your clicks (`thinkcut_edit.py home --wait`).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/chat-dark.png">
  <img alt="Chat sidebar beside the Cover column: you pasted a cover screenshot (thumbnail under your message) and asked the AI to move the red arrow; the AI is working and lists the files it read and the command it is running; a status line above the input shows the current step and elapsed time, and one queued message waits below it." src="docs/screenshots/chat-light.png" width="880">
</picture>

Press **⌘K** for the chat sidebar. On a project it shares the project's session (“bring in the three B-roll clips on my Desktop”, “where are we?”); on the home page it handles creating projects and finding things. Long jobs (covers, animations, the chapter bar, B-roll, publishing copy) run as parallel subtasks, each a card in the chat showing its current step. Paste screenshots with ⌘V, drag images in, or use the paperclip; the AI sees them. While the AI is working you can keep typing: “Queue” (⏎) sends your message when the current turn finishes, “Interject” (⌘⏎) sends it now (Claude Code takes it mid-turn; Codex stops the current step and continues with it). A status line above the input shows the current step and how long it has taken. Type / for slash commands such as /goal (keep working until a goal is met), /compact, /context, ThinkCut's skills, /clear, /stop and /model; commands that change permissions or turn off the sandbox are refused. Exporting, publishing and finalizing are never done from chat — they only count when you click them on the page.

## Security

- **Two gates only you can open:** exporting the full video (finalize the Review column) and publishing (you press publish in Yixiaoer; ThinkCut only saves drafts and blocks publish commands).
- **Background AI works like your terminal session:** the background Claude Code / Codex can run commands, write files and use the network, and drives ThinkCut's programs and DaVinci Resolve directly — but it cannot click “OK”, “Final” or “Accept” for you. The DaVinci Resolve MCP is available behind a guard: rendering/exporting, deleting, switching projects and installing plugins are blocked, and it won't write while another session is writing to Resolve.
- **Keys stay private:** keys live in the Keychain and are read by ThinkCut's programs; the AI must not print or repeat them, and deletions only go to the recycle bin.
- **Your files stay local:** source footage is never modified; hand edits in Resolve are never overwritten; deleting a project moves it to a recycle folder.

## Folder names

Program folders are English (`core/` voice-over cutting and Resolve overlays, `studio/` the review desk and edit skill, `projects/` project management, `cover/` covers, `chapters/` the chapter bar, `profiles/` creator profiles, `design/` the UI spec). Some data folders, and the project folders you see in Finder (`01_原始素材`, `02_制作`, …), are Chinese.

## License

Source-available under [PolyForm Noncommercial 1.0.0](LICENSE.md): free for personal, study, research and nonprofit use; **commercial use requires a separate license from the author**. Bundled third-party code: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Contributing: [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).

## Release notes

Versions follow `0.major.minor` from 0.1.0 (older date-based versions stay in the history); 1.0.0 will mark a complete, stable release. Per-version changes: [RELEASE_NOTES.md](RELEASE_NOTES.md) (Chinese). Illustrated release notes for users, in Chinese and English: [docs/releases/](docs/releases/), also posted on the GitHub Releases page.
