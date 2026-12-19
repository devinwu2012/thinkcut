# B-roll 发布版模块

timeline/ledger/reconcile/arrange 是纯数据函数；candidates/matching/placement 与 `broll.index`、`broll.media` 串联候选、索引、补充描述、匹配和生成。service 通过 resolve_adapter/writer 负责实时读写、补偿、撤销和 CLI；离线测试使用假 SDK，不连接达芬奇或 NAS，不替代实机验收。数据约定看各文件开头的说明和对应测试。

## 验证

`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s engine/broll/live -p 'test_*.py'`；`bash bin/run_tests.sh` 会自动包含此包。
