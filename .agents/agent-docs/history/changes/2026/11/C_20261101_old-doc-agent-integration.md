---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/guides/agent-integration.md", "document-revision:a1a267e2a062df146ff037146dd885b418ac3c43"]
---

# Agent 接入：Skill、执行与会话重置

研发或验收记录。日期 2026-11-01 采用Git 提交日期。

v6 的 Computer → App / Window → Element API 通过 computer_use 执行工具接入，另有 computer_use_reset 管理会话；当前平台和桌面验收边界见支持范围。接入层使用官方 MCP Python SDK 提供 stdio 服务，由独立 Python 子进程执行顶层 await，并在同一命名空间保留变量。

Skill 和 computer_use MCP 工具可用于支持工具调用和 MCP 接入的不同 Agent；不绑定模型或 Agent 框架。tools/react_demo/ 只是其中一个接入示例，负责模型调用、ReAct 循环、交互和日志，不是 Computer Use 的运行依赖。

## 验证及边界

2026-10-08 的应用共享画中画范围、自动测试和桌面回归限制见验收记录。

v0.2 的最终验证见验收报告，包含真实 MCP 输出、内部日志、图片来源、聚焦和桌面回归。下列日期记录保留各自的历史范围；未实测故障及平台边界以报告为准。

原件 `cua-programmatic-toolkit:docs/guides/agent-integration.md`。 版本 `a1a267e2a062df146ff037146dd885b418ac3c43`。 内容摘要 `cf10040d6e51d9ba`。

[同月目录](INDEX.md)
