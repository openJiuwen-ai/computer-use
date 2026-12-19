---
topics: ["project-evolution"]
sources: ["cua-docs:e2e_tasks/compat/01-calculator.md"]
---

# 01 计算器两轮

研发或验收记录。日期 2026-12-09 采用本次登记日，实际事件日期待考。

计算器 · 300 秒 · 1 次

启动本轮独立 macOS 计算器窗口，记录其 PID。两条提示用同一个 DSH 会话、同一个应用实例，合计 300 秒。

## 验证及边界

分别在第一轮和第二轮结束后读取该进程的计算器显示区，期望值依次为 4736、4500。两轮均通过才算本次通过。

原件涉及 发给 Agent、第 1 轮、第 2 轮。

原件 `cua-docs:e2e_tasks/compat/01-calculator.md`。 内容摘要 `aaf77e571d251e76`。

[同月目录](INDEX.md)
