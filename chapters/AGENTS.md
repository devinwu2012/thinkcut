# 章节导航（`chapters/`，thinkcut-edit 第 5 步）

入口说明是 `SKILL.md`。只由“架构审查”会话改；做片子的会话不改，问题走 thinkcut-feedback 反馈单。

**在开发版改**（用户定）：改本文件夹在开发版 `<开发版目录>/chapters` 里做，不直接改使用版；使用版由“架构审查”在用户同意后发版（`python3 bin/release.py release`，见 `internal/架构审查交接.md` 第 1b 节）。
**改之前先占位**：`python3 ../bin/placeholder.py take "修改人：改什么"`。说“还有效”就停下报告；接手过期占位后先 `git status` 看对方留下的未存档改动。
**改完存档**：`bash bin/run_tests.sh` 显示“全部测试通过”→ 根目录 `VERSION` 按 `0.大改.小修` 升号（小修复升最后一位，一批新功能升中间一位）、根目录 `CHANGELOG.md` 加一行 → `git commit --author "修改人 <none@local>"` → `python3 ../bin/placeholder.py release` 放掉占位。
`配置/` 是用户的样式预设（数据）：发版不动它；要跟着存档时由架构审查拷到开发版存档再发版。
