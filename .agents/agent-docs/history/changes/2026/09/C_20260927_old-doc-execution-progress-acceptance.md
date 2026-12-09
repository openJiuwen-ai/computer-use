---
topics: ["performance"]
sources: ["cua-programmatic-toolkit:docs/execution-progress-acceptance.zh-CN.md", "document-revision:85b9d46bd2f144bb2b188b75ce92820379e31d2a"]
---

# 连续操作的执行超时（2026-09-27）

研发或验收记录。日期 2026-09-27 采用Git 提交日期。

OSWorld 第 9 题的新副本验收中，ReAct 第 18 次工具调用在一段 JavaScript 内连续输入 Total / Growth 两行。多个系统请求已成功返回，但执行器仍从整段代码开始累计 45 秒，随后杀掉执行进程。Growth 只输入了 Gro，下一调用的 App 引用也因会话清空失效。模型重新枚举、观察残留内容后才补全。

证据：.artifacts/osworld-assist-20260927/task09-fresh/react/actions.jsonl，第 18–22 次调用。它说明批量执行的截止时间与单次系统操作的截止时间发生冲突，不是这次点击落到其他窗口，也不能通过自动重放整段代码解决。

## 验证及边界

src/tests/mcp-progress.test.ts 使用同一执行器、SDK 和进程协议夹具，以缩短的看门狗复现故障。旧版连续操作在第 7 次回执后被截断；新版完成全部 20 次输入，执行时长超过两个看门狗周期，命令日志确认恰好 20 次派发，变量继续有效。

另外确认持续打印不能阻止超时、成功命令之后的同步死循环仍终止、没有回应的命令开始不能无限续期。4 项新增测试和 37 项既有 MCP 接入、取消、反馈、输出与生命周期测试全部通过。证据：.artifacts/progress-watchdog-baseline.log、.artifacts/progress-watchdog-regression.log。

原件涉及 真实失败、客户端同步续期、真实 LibreOffice 连续调用。

原件 `cua-programmatic-toolkit:docs/execution-progress-acceptance.zh-CN.md`。 版本 `85b9d46bd2f144bb2b188b75ce92820379e31d2a`。 内容摘要 `e96e527e37735d4d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/85b9d46bd2f144bb2b188b75ce92820379e31d2a/docs/execution-progress-acceptance.zh-CN.md)

[同月目录](INDEX.md)
