# 封面（`cover/`）：给 Codex 与 Claude Code 的说明

这里是封面能力（脚本、Skill、画风参考），不是成品目录。

**做封面**：用户说"做封面"或给视频标题要封面时，完整读取 `skill/thinkcut-cover/SKILL.md` 并严格照做，用户不必点名 Skill。风格和排版已经定稿，不要自行改动。

**接入新 Mac**：`bash bin/setup_mac.sh`；`codex login` 要本人跑一次。

**从 shell 启动 `gen`**：始终加 `< /dev/null`，后台运行也一样。

## 修改本共享能力：占位与存档

只用本能力做封面、不改代码或文档时，不受本节约束。

**在开发版改**（用户定）：改本文件夹在开发版 `<开发版目录>/cover` 里做，不直接改使用版；使用版由“架构审查”在用户同意后发版（`python3 bin/release.py release`，见 `internal/架构审查交接.md` 第 1b 节）。用户是非技术人员，git 操作由 AI 代做，并用中文汇报。

**改之前先占位**：`python3 ../bin/placeholder.py take "修改人：改什么"`。
- 它说“占位还有效”：别的会话正在改。告诉用户里面写的修改人和修改内容，然后停止，不碰任何文件。
- 它接手了过期占位：先 `git status`，有对方留下的未存档改动就对着反馈单逐条审，对的留、半截的补完，单独存档，不混进本次存档，并告诉用户。
- 没有占位：建好后也先 `git status`，不属于本次的未存档改动先告诉用户，不混进本次存档。

**改完后存档**：`bash bin/run_tests.sh` 显示"全部测试通过"才能继续：
1. 根目录 `VERSION` 按 `0.大改.小修` 升号（小修复升最后一位，一批新功能升中间一位），根目录 `CHANGELOG.md` 末尾加一句。行为有变化时同步更新 `SKILL.md` 和 `README.md`。
2. `git add -A`，核对暂存区里没有成品、缓存、钥匙或占位文件，然后 `git commit --author "修改人 <none@local>" -m "MM-DD 修改人：一句话中文说明"`。
3. `python3 ../bin/placeholder.py release` 放掉占位，告诉用户新的版本号，并说明使用版发版后才用上。

测试没通过就不存档，说明情况，由用户决定继续还是放弃；放弃时只恢复本次的改动。无论结果如何，最后都放掉本次的占位，不动别人还有效的占位。不得改写或删除已有的存档历史：退回用 `git revert`，不用 `reset --hard`（使用版整个退回上一次发版前用 `python3 bin/release.py rollback`）。
