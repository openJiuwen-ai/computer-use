---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/agent-integration.zh-CN.md", "document-revision:f20cc177e9ae2227773641c3c46746aac0618b50"]
---

# Agent 接入：一份 Skill、一个 MCP 工具

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

Computer → App → Element API 通过一个 MCP 工具接入，当前三个操作类共包含 23 个公共方法、13 种后端通信命令；v3 迁移和桌面验收状态见实现进度。接入层使用官方 MCP TypeScript SDK 提供 stdio 服务，以 Node.js REPL 执行 JavaScript 并保留变量。

Skill 和 computer_use MCP 工具可用于支持工具调用和 MCP 接入的不同 Agent；不绑定模型或 Agent 框架。tools/react_demo/ 只是其中一个接入示例，负责模型调用、ReAct 循环、交互和日志，不是 Computer Use 的运行依赖。

## 机制与选择

同一连接一次执行一个代码片段，重叠调用立即报错。片段内仍须逐个 await SDK 操作；不提供后台任务或轮询工具。

执行器在连续 45 秒没有原生命令进展时重置会话。当前调用内的命令开始／结束会刷新此计时器，正常连续操作不受整段代码 45 秒总时限截断；打印、定时器、预览和后台诊断不续期。单条系统命令仍有自己的请求期限与取消清理，后置观察另有 6 秒采集预算、8 秒反馈与清理硬期限，不能靠命令进展延长。代码最多 65,536 个字符，输出最多 8 MiB / 128 个内容块。达到输出上限会报错，已收集输出仍可返回。

## 验证及边界

v0.2 的最终验证见验收报告，包含真实 MCP 输出、内部日志、图片来源、聚焦和桌面回归。下列日期记录保留各自的历史范围；未实测故障及平台边界以报告为准。

npm test 包含真实 MCP 客户端经 stdio 的接入测试，以及执行器的超时、取消、并发和生命周期检查；这些自动测试不操作真实桌面。npm run check 检查实现与现有 API 文档示例的类型。

原件 `cua-programmatic-toolkit:docs/agent-integration.zh-CN.md`。 版本 `f20cc177e9ae2227773641c3c46746aac0618b50`。 内容摘要 `cc5480042d2ca767`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f20cc177e9ae2227773641c3c46746aac0618b50/docs/agent-integration.zh-CN.md)

[同月目录](INDEX.md)
