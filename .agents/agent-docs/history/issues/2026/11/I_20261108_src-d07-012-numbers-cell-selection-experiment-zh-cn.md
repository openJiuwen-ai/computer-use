---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D07-012-numbers-cell-selection-experiment.zh-CN.md"]
---

# D07-012 单元格选择与遮挡诊断的分离验证

原始问题快照 `D07-012-numbers-cell-selection-experiment.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

现有实机证据证明正确 C2 被三次定向路线保留，其中一次已确认 Numbers 35195 处于前台。三次都在准备阶段结束，请求的点击没有派发。窗口内坐标 (200,158) 换算为屏幕 (290,188)。此点同时落在真实桌面的 Calendar Window 7 (18,48,300,373)。模型第一次显式全局点击使 Calendar 429 成为前台，展开了原事件检查器。随后单独改变窗口叠放顺序，再点同一屏幕坐标才选中 C2。浮窗接收方有独立证据，原定向路径的具体窗口命中状态当时没有采样。实际日志 · 问题记录

当前 94c66ae 已有 NativeCellSelectionPreparation。它能保留精确的原 Cell、Row、Table、Region 和 Window，并通过 Table 的 AXSelectedCells 选择原 Cell。它只注册为指定单元格插入文本的准备，D07-012 的第一处失败发生在之前的点击。本轮证据不能证明该准备在本次受遮挡状态下可用，也不能证明它等价于人手点击。历史已有同类型原 Cell 选择成功、同时未能建立编辑器归属的实机记录，可复用其验证方法。已有 AXPress 对照显示普通单击只选中，AXPress 进入编辑。这个差异必须保留。


来源 `cua_issues:historical/source-records/replay-200-20261108/D07-012-numbers-cell-selection-experiment.zh-CN.md`。

[同月目录](INDEX.md)
