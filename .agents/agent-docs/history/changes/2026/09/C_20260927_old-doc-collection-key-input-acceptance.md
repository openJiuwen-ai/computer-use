---
topics: ["target-binding"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/collection-key-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 集合行的按键接收者

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27，跨应用发布验收在访达重命名中发现：row.click() 已选中文件，但紧接着 row.pressKey("Return") 仍要求该行成为键盘焦点，因应用报告焦点在列表上而拒绝。后续 App 按键也被尚未完成的元素输入意图阻止。

## 机制与选择

集合中的行是操作对象，表格／列表才通常是键盘响应者。原来只有菜单项为这种关系准备了专门流程，普通行进入了文本控件的聚焦流程。不是因为访达缺少键盘支持，也不能用忽略所有焦点校验解决。

将原菜单选择输入流程统一为集合选择输入。对于有明确原生关系的行，focus() 和 pressKey() 会：

## 验证及边界

本改动只识别具有确证选区／直接集合关系的行与既有菜单项，不把任意祖先、相邻控件或表格中的所有单元格当作键盘接收者。访达重命名还暴露了另一个独立问题：临时文本编辑器直接出现在 AXWindows 中，却没有窗口角色和反向窗口属性。集合按键修复不能单独解决它，也不能由原生夹具通过推断访达完整重命名已经通过。最终跨应用结果以发布验收报告为准。

使用真实 AppKit NSTextField 和 NSTableView 的独立 SelectionKeyboardProbe，不依赖访达。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/collection-key-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `a867db1d1e673c4c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/collection-key-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
