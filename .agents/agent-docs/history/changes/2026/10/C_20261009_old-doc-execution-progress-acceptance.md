---
topics: ["performance"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/execution-progress-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 连续操作的执行超时（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

OSWorld 第 9 题的新副本验收中，ReAct 第 18 次工具调用在一段 JavaScript 内连续输入 Total / Growth 两行。多个系统请求已成功返回，但执行器仍从整段代码开始累计 45 秒，随后杀掉执行进程。Growth 只输入了 Gro，下一调用的 App 引用也因会话清空失效。模型重新枚举、观察残留内容后才补全。

## 验证及边界

tests/integration/mcp-progress.test.ts 使用同一执行器、SDK 和进程协议夹具，以缩短的看门狗复现故障。旧版连续操作在第 7 次回执后被截断；新版完成全部 20 次输入，执行时长超过两个看门狗周期，命令日志确认恰好 20 次派发，变量继续有效。

另外确认持续打印不能阻止超时、成功命令之后的同步死循环仍终止、没有回应的命令开始不能无限续期。4 项新增测试和 37 项既有 MCP 接入、取消、反馈、输出与生命周期测试全部通过。证据：.artifacts/progress-watchdog-baseline.log、.artifacts/progress-watchdog-regression.log。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/execution-progress-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `fcbe440ca6d8a85d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/agent/execution-progress-acceptance.zh-CN.md)

[同月目录](INDEX.md)
