---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-INPUT-02-trackmate-effective-threshold.md"]
---

# VMRUN-INPUT-02：TrackMate阈值字段AX10与正式运行0不一致

原始问题快照 `VMRUN-INPUT-02-trackmate-effective-threshold`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

旧AX10与正式threshold0不同；控件正式配置模型在action/focusLost提交读取，当前AXSelectedText＋physicalNext能得threshold10，二路线同时改变。


## 定位或复核

状态：当前原公开 API 链已实机验证（无新增补丁）；旧内部路线的单轴因果仍未确认。

事实：D16-043 continuation：公开element1330.typeText(10,replace=True) dispatched，随后AX显示10；正式Next运行日志threshold0.0、98157spots。已先读，再清除旧预览重观察，未重放文字。不能由任务失败直接归SDK；待区分控件commit/输入实现/应用。无LAP结果。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-INPUT-02-trackmate-effective-threshold.md`。

[同月目录](INDEX.md)
