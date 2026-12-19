---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-066/attempt-001/evidence/ui-only-replay-audit.zh-CN.md"]
---

# D11-066 断开连接的 UI-only 回放审查

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

按公开工具日志原序检查 94 条 computer_use 代码和最后一次已确认的 reset。使用现有 PolicySession 与断开的 Relay 做两次一致性核对。原始代码逐字保留，JSON-RPC 信封从日志重建，已准入的信封不改写。每次准入仅用原始结果回执驱动能力状态，拒绝整段不转发且不保留赋值，reset 仅在原始成功回执后清空状态。整个审查未执行 actor 代码或连接客体。现有 12 项策略与假上游 stdio 测试全部通过。 原始工具日志 · 策略逐项结果 · 转发核对

64 条静态准入 · 60 条原本成功，4 条原本报 SDK 或观察错误（e24、e40、e43、e56）。准入对原生执行结果没有改判。

原件涉及 三页任务的可用子集。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-066/attempt-001/evidence/ui-only-replay-audit.zh-CN.md`。 内容摘要 `4e3439d50d801ff2`。

[同月目录](INDEX.md)
