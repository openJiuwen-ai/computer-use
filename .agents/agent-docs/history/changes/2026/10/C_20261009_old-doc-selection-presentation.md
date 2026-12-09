---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/selection-presentation.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 选择项的展示语义

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

无障碍树用 selectable 表示当前 .click() 的路线是选择该项；已经选中时显示 selected。这类项目不再同时标 clickable。普通按钮的原生主动作、已确认的鼠标点击路线等仍显示 clickable。

## 验证及边界

当前 macOS 后端的 selectable 来自执行层复用的 selectionTarget 解析，包含控件归属和可写选择属性等证据，不是仅根据角色或名称推断。展示层沿用该事实，原生快照、元素引用、能力三态与点击执行路线均不变。

已声明 AXPress 的普通命令菜单项不属于这条选择路线，继续显示 clickable。没有原生主动作但已有可靠鼠标路线的控件也继续显示 clickable。任何标记都不是动作结果保证；执行时仍需重新验证目标和桌面模式。

原件涉及 实现边界、回归覆盖。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/selection-presentation.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `aee61cae1089618a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/selection-presentation.zh-CN.md)

[同月目录](INDEX.md)
