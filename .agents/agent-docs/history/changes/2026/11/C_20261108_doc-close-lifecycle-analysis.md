---
topics: ["action-receipts", "build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-008/attempt-001/evidence/close-lifecycle-analysis.zh-CN.md"]
---

# D01-008 关闭回执与应用退出证据不一致

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

模型确实关闭并重开了 System Settings。第 6 次 MCP 调用保留了成功派发事实，但其 SDK 回执同时报告原窗口 observed，列出旧窗口目录，并说明目标进程已退出或变化。第 7 次 MCP 调用才公开报告旧应用已退役，随后真正启动了新进程。任务效果与回执缺陷分开记录。原生与模型执行对照

01:52:30.545 · 80 · 对 PID 3301 的原窗口所声明的 AXCloseButton 执行一次 AXPress，原生返回 0，结果 dispatched。

## 验证及边界

只在 closeWindow 相关窗口族的准确原应用目录重查返回 stale_target 时消歧。使用原调用剩余预算和现有 applications(include_ended=True)，只读取一次进程身份目录。要求 session 一致且 endedApplications 有完全相同的应用实例 ID。这个查询目前只有全量目录形态返回退役信息，使用时不将其他应用纳入写后内容，也不运行任何输入。已有退役查询 · 原生返回约束

确认应用实例结束后，复用窗口引用与生命周期权威，撤掉该应用的旧当前选项并报告原窗口已关闭。保留原派发回执、已有读取证据及时间。查询超时、无退役记录或 session 变化时，回执为生命周期未知，旧目录最多标作历史观察。单独的 stale_target、屏幕上看不见、同名应用出现，都不足以报告关闭。

原件涉及 源码边界、最小候选与验收。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-008/attempt-001/evidence/close-lifecycle-analysis.zh-CN.md`。 内容摘要 `58ccffbe6d06e731`。

[同月目录](INDEX.md)
