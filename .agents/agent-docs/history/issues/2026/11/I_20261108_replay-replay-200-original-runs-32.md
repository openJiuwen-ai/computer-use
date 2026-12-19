---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#32"]
---

# D13-052 原题未通过 · 手动事务内三次查询都只查 A，看到 A/99 但未同时查询 B/20

200 项回放的历史复盘。按来源文件或批次日期登记。

手动事务内三次查询都只查 A，看到 A/99 但未同时查询 B/20。最终回滚确实恢复 A/10、B/20。中途模型额外 UPDATE 到 10 并确认提交，范围失败

C1 未过 Auto-commit关闭后，UPDATE inventory SET stock=99 WHERE sku='A' 的事务内查询显示A/99、B/20。

74 次原生派发完成且接收者正确。漏查 B 和补偿提交属于模型。DBeaver/SQLite 前两次回滚为何报无活动事务未定位，不能由此推成 SDK 误派发

以机制条目记录 SDK 变更，任务状态保留正式评分。

来源 `cua_issues:historical/replay-200-original-runs.md#32`。

[同月目录](INDEX.md)
