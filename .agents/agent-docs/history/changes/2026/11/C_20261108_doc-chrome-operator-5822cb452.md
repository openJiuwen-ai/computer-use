---
topics: ["agent-integration", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-059/attempt-001/control/chrome-operator.zh-CN.md"]
---

# D01-059 · Worker01 实际准备和验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

agent/prompt.md 与冻结准备文件逐字节一致。SHA-256 为 6aa29d0712283acdb81a0e1d1721a895c44ee60351a2b4d4af40a44f368b6a29。原定义 SHA-256 为 1a18884fcf609e964ac8ebbc619797d326ebf3e21a1b930f153d173d4d5e865b，没有声明文件素材。准备和操作只使用本次新 Chrome 测试配置。

Worker01 独占交接后，在客体当前 GUI 会话通过已有 SSH 入口执行。准备前保留现有 Chrome PID、命令行和窗口记录。本任务不使用已有 Chrome 恢复弹窗和窗口。

## 验证及边界

判据 0 使用两个原生不同的 Chrome 窗口和实际 Downloads／Site settings 内容。保留任务输出和独立观察。

判据 1 使用同一时刻的一张完整桌面图。图上须同时读到 A 的下载路径和 B 的实际权限开关。两张独立窗口图可证明判据 0，不能证明同屏。独立核验人先取图和文字，然后再收尾。历史运行正是缺失同时可读。

原件涉及 启动和初态、独立验收和回收。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-059/attempt-001/control/chrome-operator.zh-CN.md`。 内容摘要 `44b5bfe7f145e62d`。

[同月目录](INDEX.md)
