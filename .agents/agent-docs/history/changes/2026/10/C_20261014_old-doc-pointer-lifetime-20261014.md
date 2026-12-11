---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-lifetime-20261014.zh-CN.md", "document-revision:6b0e42032bf591c3ca8a4058bdc2025799c465ab"]
---

# kill 后的虚拟鼠标与会话退出（2026-10-14）

研发或验收记录。日期 2026-10-14 采用来源文件或批次日期。

用户报告普通 kill Agent／uv 后仍看到鼠标。虚拟鼠标由独立 Swift 后端绘制，不属于 Agent 的进程。检查时桌面上有两个实际浮层：PID 29841 属于 ReAct 链路，PID 31354 属于另一条 MCP 链路；两条链路当时都仍存活。它们并非已退出进程留下的同一份图像。

使用独立 AppKit 窗口、真实 ReAct CLI 和真实 MCP，只将模型回复替换为确定的测试回复；不调用模型服务、不修改业务应用。按本轮后端 PID 区分鼠标，不按标题清除全部浮层。

## 机制与选择

POSIX CLI 捕获启动父进程，并每 100 毫秒检查父子关系。父进程退出时触发既有 AbortSignal，依次清理 MCP 与原生连接；不按进程名称扫描或杀死其他会话。用父子关系检查避免误认复用的 PID。Windows 的父进程语义不同，此监测明确只用于 POSIX，未宣称 Windows 已验收。

macOS Driver.shutdown() 开始时即撤下鼠标，输入取消、配对释放和共享捕获停止仍按原有流程收尾。

## 验证及边界

真实链路验收通过，覆盖 uv → Agent → MCP → 执行器 → 原生驱动：

该次验收同时检查了 Agent 自身 PID，其他 MCP 会话没有被清理。输入范围仅为独立夹具的只读观察，测试期间保持屏幕唤醒。真实 CLI 执行日志和 MCP 日志保留；没有重跑用户完整业务任务。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-lifetime-20261014.zh-CN.md`。 版本 `6b0e42032bf591c3ca8a4058bdc2025799c465ab`。 内容摘要 `0ffca4953411ddb0`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6b0e42032bf591c3ca8a4058bdc2025799c465ab/docs/archive/acceptance/2026-10/agent/pointer-lifetime-20261014.zh-CN.md)

[同月目录](INDEX.md)
