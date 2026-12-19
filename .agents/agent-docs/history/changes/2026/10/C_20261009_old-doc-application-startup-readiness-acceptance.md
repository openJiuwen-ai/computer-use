---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/application-startup-readiness-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 应用启动注册就绪验收（2026-09-28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

跨应用回归首次读取 AppKit 夹具时，后端报告 target process exited or changed。诊断记录显示：已经捕获了进程 PID、内核启动时间和可执行路径；isTerminated=false；AppKit 的按 PID 查询在捕获和校验时均暂时为空。旧校验在查询内核当前身份前就以 currentApplication 拒绝。

## 机制与选择

ApplicationDiscovery.resolve 原有等待循环首先调用正常运行阶段的 BackgroundTarget.validate()，之后才检查 isFinishedLaunching。如果启动回调早于 AppKit 注册条目可查询，第一步就会抛出 stale_target，等待循环没有机会等待。

现在分开“当前进程是否还是同一个”与“应用是否已经就绪”：

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/application-startup-readiness-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `577cbb4db136188e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/application-startup-readiness-acceptance.zh-CN.md)

[同月目录](INDEX.md)
