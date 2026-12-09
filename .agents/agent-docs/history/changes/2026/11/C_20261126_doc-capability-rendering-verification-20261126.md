---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/capability-rendering-verification-20261126.zh-CN.md"]
---

# 能力渲染的实现与复验

研发或验收记录。日期 2026-11-26 采用来源标明的日期。

2026-11-26。工作树为 ax-rendering-pipeline/computer-use，基于 a3f4eb8f 及工作树已有改动。本次本机验证使用该树重新编译的 Rust 读引擎与 macOS 开发裸驱动。所有示例中的数字均为相应观察会话的编号。能力渲染设计

系统设置「辅助功能」列表的完整观察包含下面这一行。左侧编号属于可选择的授权记录，右侧编号属于具有开关值和菜单动作的控件。可以把这一行截离表头单独阅读。

## 机制与选择

一个编号有一个本地片段，顺序为编号、值符号、角色、能力或状态、名称。集合提取共性时保留成员的选择、禁用、编辑及展开等本地信息。完整观察组合这些片段，diff 使用对应对象的片段；邻接和同名不会转移能力。

值有充分证据时显示复选、混合和单选记号。实测 NSSwitch 同时可能呈现为 AXCheckBox 或 AXButton 加 AXSwitch 子角色。渲染读取子角色及值，普通数字按钮继续显示数值。以保留记号起头的字面名称加引号。

原件 `cua-docs:geo-a11y-compress/capability-rendering-verification-20261126.zh-CN.md`。 内容摘要 `9c7914ee7f385c1c`。

[同月目录](INDEX.md)
