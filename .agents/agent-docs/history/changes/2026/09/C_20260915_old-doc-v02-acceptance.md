---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/v02-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# v0.2 接口与真实桌面验收

研发或验收记录。日期 2026-09-15 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-15。TypeScript、macOS 驱动、MCP 和 Skill 已同步为 v0.2。保留 Computer → App → Element、AppState 的 text/screenshot 两个字段和一个 MCP 工具；公共方法只新增 Element.focus，共10个方法、8种后端命令。

## 验证及边界

空值、未知值、字段边界 · Value: ""、Value: 、Value: " " 分别表示已知空、未知、真实文字。逗号、引号、Tab、首尾空白正确转义。见 01。

多行与长正文 · 8,000字符预算以独立 Omitted: 2943 characters (Value) 表示截断；正文中伪节点、伪焦点摘要、原有 Omitted 文字仍留在 · 续行中。

原件涉及 验收结果、46格任务、根据实测追加的修正、复验与范围。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/v02-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `1baad6038716aa07`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/v02-acceptance.zh-CN.md)

[同月目录](INDEX.md)
