---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-client-execution-20261111/README.zh-CN.md"]
---

# Rust SDK 同步客户端执行生命周期

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

Computer 的同步 API 和 MCP 的宿主运行时都使用 SessionExecutor。本切片将关闭状态、任务准入与登记、取消目标选择、活动任务排空、资源登记和退役顺序交给 Rust。宿主继续使用原 asyncio 事件循环和 Task、threading.Thread、真实 threading.Event、ContextVar、Future 等待与解释器异常处理。MCP 仍通过 cancellation.cancelled.is_set() 查询同一个 Event，原预算优化路径仍能识别其绑定方法。

调用线程保留调度前的检查，真正运行用户操作前在原事件循环再次检查。所有完成或失败的任务都在原 Task 的 finally 释放。同步等待的 CancelledError 转换和 KeyboardInterrupt 对 Future 的取消仍由宿主执行。

原件 `cua-docs:evidence/sdk-rust-client-execution-20261111/README.zh-CN.md`。 内容摘要 `fc0105430be0f272`。

[同月目录](INDEX.md)
