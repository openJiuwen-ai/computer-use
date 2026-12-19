---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/environment/worker01-disk-pressure-20261109.zh-CN.md"]
---

# Worker01 磁盘耗尽与恢复

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D15-061 在 2026-11-09 00:07–00:11 CST 实际重放。前置检查确认两份输入哈希和空输出目录，但当时没有验证临时文件和日志可写。应用已打开原始图层和表格，随后在输出目录创建 GeoPackage 失败。同一阶段 SDK 回包报告 ENOSPC，客体日志目录未建立，临时文件分配失败，独立 Swift 清点也返回 other(28)。APFS 同期显示 100%，约 110 MiB 可用。不能从数据库错误文字单独定位 SQLite 内部失败点。 现场环境

本次另外有独立的任务错误。模型用 material_id 对 part_id，最终三行的关联字段全部为 NULL；实际越界读取了既有 Finder 窗口。正式记录是结果和范围都失败。磁盘恢复后的独立观察证实这些终态，保留了初次运行结果。 正式结果 · AX 引用变化取证

原件涉及 日志体积的来源、逐轮日志容量维护。

原件 `cua-docs:evidence/replay-200-20261108/environment/worker01-disk-pressure-20261109.zh-CN.md`。 内容摘要 `2dbe42c79bcd8d42`。

[同月目录](INDEX.md)
