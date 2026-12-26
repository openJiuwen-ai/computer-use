---
topics: ["performance"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/decision-osworld-20261005.zh-CN.md@c5882cbd0be3", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Decision 延迟与 OSWorld 对照（2026-10-05）

设计或调查。日期 2026-10-05 采用来源文件或批次日期。

决策数和读取数扩大。 Worker 对同一菜单、截图反复查询；短响应很快，但多次往返累计超过普通路径。只读重复检测已经在后续真实执行中触发，不能把被截断的次数直接视为端到端节省。

完成判断和任务定位不稳。 正确派发不是效果确认；旧文档、保存状态、文本框顺序和控件身份仍可能被误读。当前上下文直接保留原始路径、阶段、已派发输入语义及真实窗口选择器，但不保证模型正确理解。

## 机制与选择

同一计算器任务 123+456 包含九次点击及一次完成判断。

执行模型 · 4.951 秒，10 次请求 · 1.221 秒，2 次请求

## 验证及边界

固定版本验收通过 tools/acceptance/react/acceptance-decision-task.mjs 执行；metadata.json 记录代码、Skill、模型与输入，trace.jsonl / actions.jsonl 记录执行，artifact-checks.json 和 trajectory-review.json 分别记录文件与界面/范围核验。tools/acceptance/analyze-decision-run.mjs 复算主模型、执行模型、MCP 和原生阶段时间。原生阶段嵌套于 MCP，不能再次相加。

独立文件检查器只验证明确列出的内容、格式、排序或图像规则，不是完整官方 OSWorld 评分器。对于无法解析的格式继承、截图空白或应用回执与视觉不一致，保留未知，不改写成通过。后续若要发布“相比普通模式效果不劣化、降低 80%”，仍须在同一最终版本、可恢复的初始桌面上重复配对，而不是沿用本表的最好结果。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/decision-osworld-20261005.zh-CN.md@c5882cbd0be3`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `c923345cffd662fa`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-10/agent/decision-osworld-20261005.zh-CN.md)

[同月目录](INDEX.md)
