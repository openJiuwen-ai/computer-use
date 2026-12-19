---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/SLICER08-WRITE-03-coordinate-layout-shift.md"]
---

# SLICER08-WRITE-03 — 观察图到坐标点击之间的布局变化线索

原始问题快照 `SLICER08-WRITE-03-coordinate-layout-shift`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：未定；归因证据：部分确定。

原图局部点按冻结映射正确变换为612,307，窗口/frame不变，无准备/滚轮/拖动；后态scroll及布局确变，业务值未见改变。


## 定位或复核

状态：待归因线索，尚未确认为项目错投；优先级与最终状态由 root 判定。与 SLICER08-WRITE-02 的 popup owner／AXPress 消费分开。

保留原证据：client/mcp-e5fedba4571f-007.json／007-03.png、008.json、009.json／009-02.png，对应 request-... 原参数，以及同次完整原生 journal（待管理者归档）。不能把后图坐标倒套前图，也不能仅凭 Interpolate 报焦点认定复选框被错误切换；目前未观察到无请求控件内容改变，未判P1。


来源 `cua_issues:historical/source-records/cua-dataset/SLICER08-WRITE-03-coordinate-layout-shift.md`。

[同月目录](INDEX.md)
