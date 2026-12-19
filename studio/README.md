# 口播自动剪辑（`studio/`）

口播剪完之后的卡点动画、音效、字幕、章节导航条、达芬奇审核线和 4K 导出。Skill 名是 `thinkcut-edit`，流程和规则见 [skill/thinkcut-edit/SKILL.md](skill/thinkcut-edit/SKILL.md)；命令看 `python3 skill/thinkcut-edit/scripts/thinkcut_edit.py -h`，进度和下一步看它的 `status`。

新 Mac：`bash bin/setup_mac.sh`；离线测试：`bash bin/run_tests.sh`。

`skill/thinkcut-edit/scripts/tools/`：无头 Chrome 截图小工具，重出老片子的代码动画时用（老代码动画模板 `assets/animation_template/` 2026-11-21 下线，老做法见 `references/历史做法.md`）。
