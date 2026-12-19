# 剪辑 AI 程序目录（给 AI 助手）

口播视频剪辑自动化：撰稿 → 初剪 → 精修 → 发布。用户在对话里和 AI 说、在达芬奇里看；AI 跑命令，把结果（文件路径、时间线名、静帧、文案）发在对话里；人拍板的事只认用户在对话里的原话（见 `studio/skill/thinkcut-edit/SKILL.md`「和用户怎么确认」）。命令和参数看各入口的 `-h`：项目 `python3 projects/bin/project.py -h`，剪辑 `python3 studio/skill/thinkcut-edit/scripts/thinkcut_edit.py -h`，配置和 IP 规矩 `python3 bin/thinkcut_config.py -h`。

## 规矩
1. 做项目时不改程序和说明；要改的写反馈单（thinkcut-feedback）。
2. 项目的东西都放项目自己的文件夹；本机只留程序和**用完即删的临时文件**。
3. 整片导出、正式发布只有人能放行；删数据、对外发消息、付款先问；要删的东西放回收站。

**两条通用做法**
- **给用户看的内容只在对话里说，或放 Claude 文档，不写成 MD 文件**（交付清单、目标、方案、总结）。用户明确要求才写 MD。程序要读的记录照写：`反馈记录.md`、项目文案 `03_成片/<项目名>.md`、反馈单、问题台账。
- **默认用满电脑性能**：渲染、截图、抽帧、转码默认并行（截图类 12 路够了）。达芬奇同一时间只让一个会话写。

## 5 个技能

| 技能 | 用户会这么说 | 入口 |
|---|---|---|
| thinkcut-edit 剪辑 | 剪口播、配 B-roll、做动画/成片、花字音效、导航条、导出 | `studio/skill/thinkcut-edit/SKILL.md` |
| thinkcut-project 项目 | 开个项目、整理素材、存档、登记封面 | `projects/skills/thinkcut-project/SKILL.md` |
| thinkcut-upload 上传 | 上传、传到蚁小二、存草稿 | `projects/skills/thinkcut-upload/SKILL.md` |
| thinkcut-cover 封面 | 做封面 | `cover/skill/thinkcut-cover/SKILL.md` |
| thinkcut-feedback 反馈 | 反馈、收尾、复盘 | `studio/skill/thinkcut-feedback/SKILL.md` |

数据文件夹：`素材库/`（音效、字体、素材索引）、`B-roll学习库/台账索引.json`（审核线靠它找回主线台账，不能删）。参与开发见 [CONTRIBUTING.md](CONTRIBUTING.md)。
