---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/peekaboo-hammerspoon-controls-research.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Peekaboo、Hammerspoon：控件展示与操作解析调研

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

两个项目都没有提供可以直接替换本项目的、保留完整界面语义的控件投影层。

Peekaboo 更接近 Agent 工具：有编号、标签补全、能力提示、窗口范围和操作路由。但主要观察结果是扁平分类列表，能力还包含角色／关键词推断，尚不能当成我们的完整区域树或可靠的逐操作能力契约。

## 机制与选择

ElementLabelResolver 优先使用已有 label/title/description 等；缺少名称的 AXButton 会读取有限深度的子文字，取首个可用内容，再以处理过的 identifier 兜底。它没有因此自动合并对应子节点。可借鉴先保留已有名称、按需补标签的顺序；取第一个子文字不等于证明唯一归属。标签解析

采集中的 isActionable 优先依据角色集合；group、image、cell、row 等再查询是否提供 AXPress。结构化记录还区分值可写和已知的 enabled 状态，MCP 文本会提示 not actionable。但这些仍是通用能力，并未等同于本项目的普通点击、插入、替换、聚焦四个意图。分类规则、记录语义

## 验证及边界

allAttributeValues(true) 批量读取属性，并可保留单项 AX 错误。它能区分属性没有值、读取失败与真正返回值，适合诊断不规范应用。正式读写方法也会返回错误；便捷的属性语法不适合需要保留错误的调用。批量属性读取

但 elementSearch 中总属性读取失败仍可能经 or {} 变成空表。不能仅借用了这个遍历器，就声称返回的树没有遗漏。我们应保留当前字段／子树的部分可用状态，按需继续读取。

原件 `cua-programmatic-toolkit:docs/research/control/peekaboo-hammerspoon-controls-research.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `f9f491a7439b27aa`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/research/control/peekaboo-hammerspoon-controls-research.zh-CN.md)

[同月目录](INDEX.md)
