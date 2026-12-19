---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/capture-reset-20261008.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# 会话重置与系统捕获标记验收（2026-10-08）

研发或验收记录。日期 2026-10-08 采用来源文件或批次日期。

新增独立 MCP 工具 computer_use_reset({})。macOS 后端为已观察窗口维持真实的 ScreenCaptureKit 流，系统提供共享标记；未改动元素输入、键盘路由或前台策略。当前契约见Agent 接入。

每个 MCP 连接拥有独立 JS 执行器。重置结束执行器，并等待原生进程的生命周期管道关闭：原生驱动由 stdin EOF 取消工作、完成输入清理、停止捕获并退出。不能确认退出时返回错误并阻止替代执行器启动；不把“已发出退出请求”当作清理成功。

原件涉及 生命周期、自动检查、实机检查。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/capture-reset-20261008.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `7d7d4608b5506cf8`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-10/agent/capture-reset-20261008.zh-CN.md)

[同月目录](INDEX.md)
