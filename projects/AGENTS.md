# 视频项目管理（`projects/`）

只维护标准目录、本地项目资料（项目.json）、归档和蚁小二内部草稿。不使用飞书文档。

- 项目规范见 `skills/thinkcut-project/SKILL.md`；上传见 `skills/thinkcut-upload/SKILL.md`。改名、移进 finish 只用 `project.py rename`／`finish`／`reopen`。
- **在开发版改**（用户定）：改本文件夹在开发版 `<开发版目录>/projects` 里做，不直接改使用版；使用版由“架构审查”在用户同意后发版（`python3 bin/release.py release`，见 `internal/架构审查交接.md` 第 1b 节）。
- 修改本文件夹：先 `python3 ../bin/placeholder.py take "修改人：改什么"` 占位（说“还有效”就停下；接手过期占位后先 `git status` 看对方留下的未存档改动）→ 改 → `python3 -m pytest -q bin/test_project.py` 全部通过 → 根目录 `VERSION` 按 `0.大改.小修` 升号（小修复升最后一位，一批新功能升中间一位）、根目录 `CHANGELOG.md` 追加一句 → 提交 → `placeholder.py release` 放掉占位。
- 正式发布始终由用户在蚁小二客户端确认；包括平台草稿在内都不调 `yxer publish`。
- 凭据只走 `yxer-safe`（本机钥匙串）；API Key 不写进项目、技能、shell 配置、日志或普通 CLI 配置。
- 已有项目先读取并分类；未经具体清理授权，不删除、覆盖或移动原始文件、手调结果、旧工程和备份。
- 原始素材默认保留。归档必须包含时间线依赖的媒体；恢复检验通过后才能讨论删除过程文件。文件名带“临时”“中间”不代表没被引用。
- 历史成片的日期按原始导出文件的修改时间，不用整理副本的时间，不猜。
- 不修改别的共享工具的规则或代码；接入现有自动剪辑项目时遵守那个项目的 AGENTS.md。
