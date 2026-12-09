---
topics: ["window-observation", "architecture"]
sources: ["cua-docs:accessibility-rendering-layout-and-content-design-20261123.zh-CN.md"]
---

# 无障碍布局与正文算法设计

设计或调查。日期 2026-11-23 采用来源标明的日期。

2026-11-23 讨论稿。源码取 codex/ax-rendering-pipeline 工作树，基底 3e5cc9ab 及其现有未提交修改。本设计面向普通公开紧凑窗口读取。管线现状 · 跨应用实测 · 策略

第 6 步，界面阅读结构 · 编号的元素、原生关系及覆盖证据、坐标空间与矩形、动作及状态的来源 · 区域和条目、其成员与顺序、已经确定的标签和值的关系、可展示的操作编号。一个条目可有零个、一个或多个操作对象，只有有证据时才给出主入口。

## 机制与选择

标注现有样本的内容、关系与预期操作编号，建立同帧确定性、来源可追溯、模型一次能否找对目标等基线。在调参前按整款应用留出样本，覆盖系统原生、Qt、网页/Electron，以及表单、表格、列表、文档和浮层。

在现有 Rust 路径上先贯通正文位置决定与 writer，用同一采集前后比较。并在几何路径使「条目成员、操作入口、某成员可否被代表」分别由所属机制决定。保留稳定编号、窗口采集、原有几何变换、对齐、区域边界和局部恢复。

原件 `cua-docs:accessibility-rendering-layout-and-content-design-20261123.zh-CN.md`。 内容摘要 `326dd68564a3cc44`。

[同月目录](INDEX.md)
