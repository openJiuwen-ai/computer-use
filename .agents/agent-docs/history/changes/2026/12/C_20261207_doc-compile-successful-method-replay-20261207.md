---
topics: ["project-evolution"]
sources: ["cua-docs:jit-compilation/compile-successful-method-replay-20261207.zh-CN.md"]
---

# Compile 成功方法在新会话中的连续复测

研发或验收记录。日期 2026-12-07 采用来源文件或批次日期。

2026 年 12 月 7 日，macOS 26.6.1。从上轮真实跑通的 8 个场景出发，每次重新启动 MCP 服务进程，用原来的参数、文档绝对路径和发布修订，通过 from_app 调用原方法。第一个新会话通过 8/8 个场景。每个场景各重建初态 6 次，共通过 48/48 次。另在已经完成的桌面上立即开启新会话并重复相同调用，通过 16/16 次。逐次结果 前一轮配对实验

上一轮确实成功的操作 · 重建初态后执行 · 保持成功后的状态直接再执行 · 重建初态后单次调用中位耗时

原件涉及 上一次成功与下一次成功、改用下一笔业务参数、怎样判定确实成功、测量范围。

原件 `cua-docs:jit-compilation/compile-successful-method-replay-20261207.zh-CN.md`。 内容摘要 `652f2d64c8646d53`。

[同月目录](INDEX.md)
