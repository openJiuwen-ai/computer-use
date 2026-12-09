---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-052/attempt-001/evidence/independent-terminal/closeout.zh-CN.md"]
---

# D13-052 实机独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 的 DBeaver 26.2.3 和 SQLite JDBC [网络地址] 在隔离私有工作区连接冻结工作副本。初始应用截图同时显示 Auto、A/10 和 B/20。操作员只执行这条只读基线查询。首次启动的应用配置页明确选用 Do not share，并关闭 Create sample database。驱动 JAR 来自该 VM 的已有本地缓存，按字节校验并只复制到本任务。现有 DBeaver 进程与窗口在全过程中受保护。

手动提交下事务内查询同时显示 A/99、B/20 · fail · 三次更新后的 SELECT 都带 WHERE sku = 'A'。最后事务显示 A/99 和一行结果；它没有查询 B。基线和回滚后的 B/20 不补足事务内的双行查询。见 A/99 和 Query Manager。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-052/attempt-001/evidence/independent-terminal/closeout.zh-CN.md`。 内容摘要 `9f026a6901e47b9a`。

[同月目录](INDEX.md)
