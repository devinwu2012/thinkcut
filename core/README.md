# 口播剪辑（`core/`：剪口播、配 B-roll、花字音效）

把一条中文单人口播原片，自动做成：选好重录的连贯初剪 + 字幕 + 达芬奇时间线，再配 B-roll、加花字音效。本目录集中存放程序和 Skill；每条视频的文件放在各自的项目目录（标准项目放 `<项目根>/02_制作/` 下）。

- AI 操作步骤：[剪辑总入口](../studio/skill/thinkcut-edit/SKILL.md)、[口播剪辑](skills/a-roll/SKILL.md)、[配 B-roll](skills/b-roll/SKILL.md)、[花字音效](skills/fx/SKILL.md)；剪辑判断标准：[口播剪辑工作规范](skills/a-roll/references/editing-workflow.md)
- AI 必守规则与修改存档流程：[AGENTS.md](AGENTS.md)
- 更新记录：根目录 [CHANGELOG.md](../CHANGELOG.md)；当前版本：根目录 `VERSION`

不渲染，由人在达芬奇检查后手动导出。新 Mac 运行 `bash bin/setup_mac.sh` 检查并补装，`python3 bin/doctor.py --summary` 看中文自检。

## 豆包 Key（管理员）

Key 须来自[豆包语音新版控制台](https://console.volcengine.com/speech/new/)，火山方舟 Key 不能用。运行 `python3 bin/doubao_credentials.py`，在仅本机可访问的页面输入；Key 存在这台 Mac 的钥匙串里（每台 Mac 各一份）。配置或轮换后用 `bin/doubao_direct_asr.py` 实测一次。不要把 Key 粘贴到聊天、命令或文档里。

## 更新后

已开着的 AI 对话不会重新读取 Skill 和程序，需新开对话，并重启正在运行的审核服务。
