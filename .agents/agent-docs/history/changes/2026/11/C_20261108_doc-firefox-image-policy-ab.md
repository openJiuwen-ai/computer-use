---
topics: ["window-observation", "agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D03-022/attempt-003/evidence/firefox-image-policy-ab.zh-CN.md"]
---

# D03-022 实际 MCP 截图提示对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

同一个私有 Firefox 主窗口完成了两次只读观察。独立身份记录为 PID 48116、Quartz 窗口 10217、进程出生戳 1794174663.806573。A 为 515904f，B 为 7319af1。两份归档都核对到各自运行路径和同一签名驱动 SHA-256 2168d4a5cf2110d7d2371e0876daa8a99faf68a9b267c64eec57102abe440c75。两次 MCP 会话的 session、connection、hello 均报告全局输入关闭。 独立窗口身份 · 基线公开返回 · 候选公开返回

归档中的操作员代码逐字一致。每次公开 caption 的 capture ID 都能连到实际交付的 1280×738 合成图，主窗口捕获为同一 PID/CG，变换均为 [1, 0, 0, 1, 4, 30]。两次 native begin 均为 read，未见 execute 或 input_activity，公开与原生 reset 均确认完成。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D03-022/attempt-003/evidence/firefox-image-policy-ab.zh-CN.md`。 内容摘要 `09f05ae6c61d17fa`。

[同月目录](INDEX.md)
