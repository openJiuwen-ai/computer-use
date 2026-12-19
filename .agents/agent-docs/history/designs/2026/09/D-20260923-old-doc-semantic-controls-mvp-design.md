---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/semantic-controls-mvp-design.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 控件展示与操作一致性：分阶段设计

设计或调查。日期 2026-09-23 采用来源标明的日期。

Swift 读取应用通过 AX 提供的角色、状态、动作和属性可写性；这些是能力判断的证据，不是统一的 canClick / canType 结果。角色描述元素是什么，不能单独证明它能执行什么操作。macOS 没有一个可跨所有应用可靠判定文字输入能力的通用布尔字段。

原始事实 · Swift 查询方式 · 可以作为何种证据 · 不能直接推出什么

## 机制与选择

CUA Driver 的 macOS 实现通过跳过 AXGroup／AXScrollArea、只给部分节点分配操作编号来缩短结果；其点击实现也提供列表祖先选择辅助。可以参考复用操作解析和明确引用范围的思路，但不能照搬按角色删除、把任何原生动作都等同为普通点击的判定。树采集、点击解析

NVDA、Orca、Chromium 对布局分类、名称来源和原始／展示结构的区分，继续作为语义投影参考，详见成熟无障碍实现调研。本项目的验收依据是模型能否从完整观察中找到正确目标，并通过该目标完成预期操作。

## 验证及边界

此阶段整合前面三项的 full 输出、协议、MCP 和真实模型行为；不扩展控件类别或增加新的公共方法。

复用现有计算器、系统设置、Finder、词典、VS Code、LibreOffice、TextEdit、自动操作的快照，并补采新内部字段所需的当前观察。旧快照缺少的新字段只能测兼容降级，不能伪造成真实能力证据。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/semantic-controls-mvp-design.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `7fce6debcbb67b10`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/2026-09/semantic-controls-mvp-design.zh-CN.md)

[同月目录](INDEX.md)
