---
topics: ["agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-BRIDGE-01-session-handle-not-process-id.md"]
---

# VMSETUP-BRIDGE-01：工具会话 handle 被误当作宿主进程 PID

原始问题快照 `VMSETUP-BRIDGE-01-session-handle-not-process-id`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：验证工具口径已更正。属于运行环境取证错误，不是 SDK 输入缺陷；旧 seal、原始 ps 观察和 GUI 结果均保留，不重跑旧 GUI。

2026-11-04 的 RStudio d37 验收中，作者报告工具会话 bridge2584 正常 close、exit0。池随后把数字 2584 直接用于宿主 ps -p，实际查到的是从 2026-10-29 已运行的 Google Chrome Helper。该数字没有经过 OS PID、birth、exe 或 argv 绑定，不能证明 MCP bridge 是否存活。池未向这个 Chrome 进程发送信号，也未操作其窗口。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-BRIDGE-01-session-handle-not-process-id.md`。

[同月目录](INDEX.md)
