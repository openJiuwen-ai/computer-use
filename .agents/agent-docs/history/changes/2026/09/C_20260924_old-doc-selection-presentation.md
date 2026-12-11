---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/selection-presentation.zh-CN.md", "document-revision:b2a618a4dc6f98cbea7e79cdc326247b6f76e077"]
---

# 选择项的展示语义

研发或验收记录。日期 2026-09-24 采用Git 提交日期。

无障碍树用 selectable 表示当前 .click() 的路线是选择该项；已经选中时显示 selected。这类项目不再同时标 clickable。普通按钮的原生主动作、已确认的鼠标点击路线等仍显示 clickable。

例如，一个色板可以返回：

## 验证及边界

当前 macOS 后端的 selectable 来自执行层复用的 selectionTarget 解析，包含控件归属和可写选择属性等证据，不是仅根据角色或名称推断。展示层沿用该事实，原生快照、元素引用、能力三态与点击执行路线均不变。

已声明 AXPress 的普通命令菜单项不属于这条选择路线，继续显示 clickable。没有原生主动作但已有可靠鼠标路线的控件也继续显示 clickable。任何标记都不是动作结果保证；执行时仍需重新验证目标和桌面模式。

原件涉及 实现边界、回归覆盖。

原件 `cua-programmatic-toolkit:docs/selection-presentation.zh-CN.md`。 版本 `b2a618a4dc6f98cbea7e79cdc326247b6f76e077`。 内容摘要 `163b8f36bf9a1e44`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/b2a618a4dc6f98cbea7e79cdc326247b6f76e077/docs/selection-presentation.zh-CN.md)

[同月目录](INDEX.md)
