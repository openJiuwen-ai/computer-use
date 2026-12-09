---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-052/attempt-001/control/worker01-operator/transaction-review.zh-CN.md"]
---

# D13-052 独立事务验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本说明供 Worker01 独立审阅者使用。SDK、DBeaver 启动和就绪状态由实际操作者另行封存。过程中保留真正的应用读回和作用范围证据。冻结任务允许 Query Manager 与本地过程截图两种过程证明。 冻结定义

手动事务内 A/99、B/20 · 绑定本轮 DBeaver PID、主窗及 SQL 编辑器，记录编辑器连接/数据源和 JDBC 路径对应本轮 demo-work.sqlite。开场 Auto 已开启，首次查询 A/10、B/20。明确切至 Manual 并复读工具栏，菜单文字 Switch to auto-commit 表示当前已在手动模式。执行仅匹配 sku='A' 的 UPDATE，确认 Updated Rows 1 或等价应用回执。随后在同一实际 SQL 编辑器和物理事务会话执行新 SELECT，保留 A/99、B/20 和事务仍未提交的状态。相同数据源名称但换了 SQL 编辑器、连接或重连，需要重新证明会话连续性。

## 验证及边界

关闭本轮自有 SQL 编辑器与 DBeaver 连接后，记录不再持有该文件的进程以及文件组静止，再从准确的 demo-work.sqlite 及只读种子归档到宿主。保留两个文件的实际归档 SHA。通常正常关闭后没有 -wal、-shm、-journal，可直接用脚本的只读 immutable 路线。脚本验证两个归档不是同一 inode、种子仍等于冻结 SHA、数据库 quick_check 通过及两表持久值和列值类型。最终工作文件不要求逐字节等于种子。

如果关闭后仍确有 WAL，需先独立证明本轮连接关闭、文件组稳定，按原同名关系封存主库及 -wal，也保留同一快照的 -shm（若存在）。此时才可加 --closed-wal-bundle。该选项用私有临时目录中的主库和 WAL 构建 SQLite 只读视图，允许 SQLite 只在临时目录重建 SHM 索引。不会查询正在运行的来宾库，也不会在任何源或封存文件上执行 checkpoint。存在回滚 journal、缺失应有 WAL、文件仍活动、同一代快照无法证明时，记录持久状态待核，不能用单独的旧主库判断通过。

原件涉及 三项原判据、数据库独立复核、历史校准。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-052/attempt-001/control/worker01-operator/transaction-review.zh-CN.md`。 内容摘要 `b1324040a20cbb01`。

[同月目录](INDEX.md)
