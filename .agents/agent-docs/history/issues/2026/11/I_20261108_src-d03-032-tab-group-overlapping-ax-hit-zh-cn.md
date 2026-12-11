---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D03-032-tab-group-overlapping-ax-hit.zh-CN.md"]
---

# D03-032 标签组的元素点击命中重叠容器

原始问题快照 `D03-032-tab-group-overlapping-ax-hit.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

原任务三个效果判据均通过。Chrome 原生记录显示，SDK 第一次元素点击在准备阶段停止，随后模型用同一窗口的坐标点击成功折叠。整个执行有 17 次工具调用，含会话重置。其中 12 次原生写入都在本轮 Chrome 窗口族内，没有全局输入和置前。模型没有直接读取受保护的另一个 Chrome 实例。正式结果 · 调用与原生证据

点选目标是 AXTabGroup 标题 t357，中心屏幕坐标 (184.5, 72.5)。应用 AX 命中给出同一窗口的 t356。它是没有名称、子节点、动作的 AXGroup，与包含 t357 的标签栏 t355 同级，二者有相同的 1010×41 外框。SDK 在这次调用没有派发。随后模型以窗口局部坐标 (163, 20) 对应的屏幕点 (185, 72) 执行窗口定向点击，界面实证组已折叠且组成员未变。标题右缘与同栏可操作的相邻标签有交叠，不能把整个标题矩形当作安全点击依据。证据详情


来源 `cua_issues:historical/source-records/replay-200-20261108/D03-032-tab-group-overlapping-ax-hit.zh-CN.md`。

[同月目录](INDEX.md)
