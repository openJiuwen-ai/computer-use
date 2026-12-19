---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/guides/input-activity.zh-CN.md", "document-revision:bdf56dbb7fe18c8b3b18f20b903655a18c8ae45e"]
---

# [macOS] macOS 输入资源使用记录

研发或验收记录。日期 2026-10-29 采用Git 提交日期。

驱动在原生写入边界默认输出 kind=input_activity, version=1 结构化诊断，握手能力为 nativeInputActivityV1。通过 MCP 执行时，记录随 backend_diagnostic 写入会话 JSONL；工具结果的 logPath 指向日志，默认目录为 ~/.computer-use/logs/。直接使用 SDK 时，通过 setDiagnosticHandler 保存诊断。

查看执行期间的共享输入与焦点请求：

## 验证及边界

didReturn.nativeInvoked=true 表示已经进入原生效果调用；HID post 返回表示已提交事件，不表示应用已消费。激活请求另保留 API 的 nativeAccepted 返回值；helper 已启动但回执丢失时 nativeInvoked 保留 null，确认未调用时记录 false。

每个活动具有递增的 sequence 和结束时的 effectCount。阅读器检查缺失起止、事件边界、序号缺口及未覆盖的 execute 请求，将不确定调用计入 possibleSharedRequests。旧驱动日志缺少这些记录时，不能据此断言没有全局输入。

原件涉及 判断依据、关联与时间、证据完整性。

原件 `cua-programmatic-toolkit:docs/guides/input-activity.zh-CN.md`。 版本 `bdf56dbb7fe18c8b3b18f20b903655a18c8ae45e`。 内容摘要 `a35db6ec2a404a15`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bdf56dbb7fe18c8b3b18f20b903655a18c8ae45e/docs/guides/input-activity.zh-CN.md)

[同月目录](INDEX.md)
