---
name: thinkcut-edit-aroll
description: 剪辑第 1 步「剪口播」（由 thinkcut-edit 入口调用，不单独当技能用）。剪中文单人口播 A-roll（重录选择、气口、吞字、跳切）、字幕校对、按用户在对话里说的改剪辑、保存到达芬奇主线及仅转写。用户说“剪 A roll / 帮我剪 A roll”（A-roll、Aroll 同义）或要求剪口播时使用。配 B-roll 用 thinkcut-edit「配 B-roll」 Skill。
---

# AI 口播剪辑

> `$AI` 是程序目录：`AI=$(cd -P ~/.claude/skills/thinkcut-edit/../../.. && pwd)`。`<片子文件夹>` 等位置和项目所属 IP 的规矩用 `python3 "$AI/bin/thinkcut_config.py" -h` 查（`show`、`rules --project <项目根>`、`where`）；IP 规矩和这里冲突时以那份为准。

## 必守规则

1. **用户改过的素材整项不再改**。开始前读 `core/AGENTS.md`（硬性边界和「用户手工定稿保护」全文）照做。
2. 实际剪辑前必须读 [口播剪辑工作规范](references/editing-workflow.md)；仅转写时读 [仅转写.md](references/仅转写.md)，不执行剪辑步骤。
3. 新达芬奇项目**不先问，按默认直接做**（用户定）：工程名＝项目文件夹名，素材按原名导入，画幅用户说了就用、没说用 3:4（4:3＝2880×2160，3:4＝2160×2880，只改目标时间线、不改项目设置），不套 LUT；这些假设在交给用户时说一句。每个项目按自己的画幅，不沿用上一项目。细则见 [工程准备](references/editing-workflow.md#工程准备与确认)。
4. **人工气口精修不能跳过**；自动精修只管停顿长度，不等于听审。
5. 字幕校对完成（`corrections … --done`）前不放进达芬奇。
6. 未通过读回核验不得报告成功；程序核验和用户听审分开说；不渲染。

剪口播、修气口、删重复、修吞字、跳切都用本 Skill，不必用户点名。可以用 Fusion，普通花字仍优先 Text+，见 AGENTS.md。

## 准备

1. 读 `core/AGENTS.md`，运行 `python3 bin/doctor.py --summary`，缺项按它的提示做。`shared_code_being_modified` 不为空时把内容告诉用户，等用户确认后再开始识别或交付。
2. 工作目录：标准项目默认 `<项目根>/02_制作/<片名>_AI剪辑/`，不放原片旁；已有目录照常用、不搬家；用户指定的优先；不能放进工作台。

## 完整剪辑：`python3 bin/edit_project.py <动作> --project-dir <项目文件夹>`

命令和参数看 `python3 bin/edit_project.py -h`。标准顺序：**prepare → 写选择 → finish → 人工气口精修与映射重建 → 字幕校对（corrections … --done，必做）→ deliver 放进达芬奇主线，用户在达芬奇里看、在对话里说哪里要改**。

用户在对话里说哪里删错、哪里要删，或 AI 发现自己写的 `review_decisions.json` 选错时：改好它 → `reopen` → `finish` → 照常人工气口精修、字幕校对 → `deliver`。`reopen` 拒绝时照它的提示办。不删审核状态文件重来；整条从头重选才另开项目文件夹。

1. **倍速**：prepare 默认只把声音做成 1.2 倍速，达芬奇里设 120%，原片不转码；剪口播里所有时间都是加速后的时间（换算见 `engine/src/speed_map.py`）。用户说不加速用 `--speed 1`。HLG/PQ（HDR）原片放进达芬奇后颜色要看一眼。deliver 后整条修音用 `polish`。
2. **prepare** `--video <01_原始素材 里的原片>`。
3. **选择**（对齐在后台时同时做）：通读 `审核/sentence_units.json`，判断重录、残句、现场交流；保留独有信息，重录取最后一遍完整正确的表达，不确定就保留。有文案时据此判断有效版本，但说法不同处保留现场原话。不改写正文。写 `审核/review_decisions.json`：

   ```json
   {"reviewer": "Codex：单次全文语义审核", "limitations": ["接缝听感需用户听审"],
    "cuts": [{"unit_id": 0, "char_start": 0, "char_end": 12, "text": "我用了很多年的苹果手机，", "reason": "重录：保留后一遍完整表达", "replacement_ids": [4]}]}
   ```

   `char_start`/`char_end` 是该句 `text` 里从 0 开始、不含结尾的位置，`text` 与原文一字不差；不删时 `cuts` 为 `[]`。`reviewer` 如实写审核方式，一次判断不得写成两次。删口吃、重复字时 `char_start` 数到真正连着重复的那一处；finish 打印的每条 `删字核对` 都读一遍删后通不通，不通就改选择、`reopen`、再 finish。
4. **finish**（项目文案自动对稿；别处的文案才加 `--script <文案.txt>`）。之后**人工气口精修**：按 [气口精修与手改学习](references/editing-workflow.md#气口精修与手改学习) 检查整片句内短语间停顿、句首句尾及重录接缝，删掉已核实的多余气口，重建统一音画/字幕映射；拿不准的保留并具体列出。
5. **字幕校对（导入达芬奇前必须完成）**：逐句通读 `审核/字幕校对.json`，按其中 `rules` 改：
   - 有文案时数字、型号、品牌、专有名词按文案写法（如“X五百”→“X500”）；没有文案时按上下文改同音字、错字、的/得；识别和实际说的完全不一样时按说话人原意改写；现场换了说法以实际说的为准，不套文案。
   - 改动存成 `审核/字幕纠错.json`（`before` 写整词；连续多字用 `ids` 按原顺序列同一句相邻编号；撤销写 `{"id": "…", "remove": true}`）：

   ```json
   [{"id": "u4c21", "before": "五百", "after": "500", "reason": "型号按文案写法"},
    {"ids": ["u3c1", "u3c2"], "before": "Mac Studio", "after": "Mac Studio", "reason": "跨词整体纠错，保留英文空格"}]
   ```

   - `corrections --file 审核/字幕纠错.json --done` 写入并标记完成；没有要改的也要 `corrections --done`。之后恢复了被删的话，要重新 `proofread`、校对、`--done`。
   - 用户纠正过的人名、品牌、型号追加到仓库根目录 `词库.txt`（按 AGENTS.md 的词库流程）；交付前把字幕里的主播名、品牌名逐个对一遍 `词库.txt`。
   - 拿不准的改动和 `possibly_missing` 里的句子告诉用户。
6. **换源**（只管倍速在达芬奇里做之前的老项目）：同帧数新版口播用 `stop` 后 `replace-source --video <新> --old <旧>`；帧数不同或声音错位就是新口播，新建项目重剪，不绕开工具手改。
7. **deliver**：细节见 `engine/src/import_mvp_delivery.py`。程序查不出旧主线上的调色、音量、缩放改动，所以开始精修前就让用户把主线改名。

其他：
- 项目定稿后 `clean` 列出能重新生成的文件和大小，告诉用户，同意后才加 `--yes` 删除。
- 失败时向用户转述 `edit_project.py` 输出的中文部分（出错了 / 下一步）。
- 配 B-roll、换备选、开 B-roll 原声或标露脸句：读 `skills/b-roll/SKILL.md`。

## 机器配音占位（没有口播录像、只有定稿文案时）

- **什么时候用**：`01_原始素材` 里没有 A roll，但有定稿文案 `03_成片/<项目名>.md` 的「口播正文」。不问用户，直接配（用户定）。
- **怎么做**：`python3 bin/doubao_tts.py --project <项目文件夹>`（做什么、产物在哪见该文件开头的说明）；然后 `finish` → 通读 `字幕校对.json` → `corrections --done` → `deliver`。交给用户时说一句口播是机器配音占位，给出 `02_制作/口播转码/机器配音占位_口播.mov` 的路径。
- **改了文案要重配**：还没建剪口播工程时直接重跑；建了就先把旧的 `机器配音占位_口播.mov`、`.机器配音.json`、`机器配音占位_口播_AI剪辑/` 挪进回收站再跑。
- **换成真口播**：不能用 `replace-source`。按正常流程新剪一条（`prepare --video <真口播>` → 选重录 → `finish` → 气口精修 → `deliver`），再在动画成片那边 `init --force --aroll <新工程>` → `words` → `beats` → 重出动画和审核线。机器配音的工程和口播源留着不删。

## 仅转写

用户只要文字、不剪时读 [仅转写.md](references/仅转写.md)。

## 验收与汇报

- 区分程序核验（结构读回）与用户听审；说明待听的接缝、拿不准的纠错和漏念句。
- 涉及删除/恢复的界面测试只在隔离状态里做；性能数据分开提音、API 往返、对齐、预览和交付，不拿缓存复用速度冒充新调用。

## 用完记经验

把用户纠正、返修、新规矩随手记进项目 `02_制作/反馈记录.md`，收尾用 thinkcut-feedback。用户要求复盘气口时，按工作规范比较源帧及实际音频，区分删停顿、修字音边缘与换台词。做项目的会话只记录，不改本能力。
