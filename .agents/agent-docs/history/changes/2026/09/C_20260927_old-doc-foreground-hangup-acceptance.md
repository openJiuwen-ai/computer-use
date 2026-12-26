---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/foreground-hangup-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 会话挂断后的前台恢复

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27，在已授权的临时前台辅助下，复现了一个通用的退出清理缺口：原生后端处理 SIGINT、SIGTERM 和 stdin EOF，但未处理 SIGHUP。终端／会话向进程组发送挂断信号时，原生进程直接结束，来不及等待当前输入取消及 ForegroundAssist.restore()。目标应用因此停留在前台。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/foreground-hangup-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `c584d54297647e3e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/foreground-hangup-acceptance.zh-CN.md)

[同月目录](INDEX.md)
