---
topics: ["input-routing", "performance"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/element-input-performance-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 元素输入的上下文记录与选区准备

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27。针对 OSWorld 第 9 题图表向导中 Element.typeText 的 30 秒超时，使用已有结果的独立副本复现。没有增加超时、修改每字符事件、自动重放输入或按应用名称分支。测试期间以 caffeinate 保持唤醒。

原件涉及 每次操作记录一次输入意图、复现与效果、等待选区恢复，再发送请求的输入。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/element-input-performance-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `4a4422a49849e144`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/element-input-performance-acceptance.zh-CN.md)

[同月目录](INDEX.md)
