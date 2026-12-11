---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-02-shotcut-open-action-unknown.md"]
---

# MEDIA-WRITE-02: Shotcut Open File AX action reported error after opening dialog

原始问题快照 `MEDIA-WRITE-02-shotcut-open-action-unknown`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

原D12-057 inspect1407已证AXButton原窗口前台及精确pointerHit；本次同语义初态使用VM01既有D12-061项目主根，fresh确认前台、正确Open File按钮且无chooser。Rootf461/c044默认DIAG0/exclusive，MCPbb9779a6e6cc/004唯一Element109.click正常dispatched，005Desktop/007真实modal OpenFile树及PNG确认picker出现。无原调用重放或坐标补救。

closed native execution4/inspect413保留readyPhysical，execute414选择windowDirected，仅PID24160/window2475一对down/up（含entry/move），零AXPress/HID/准备，全局cursor不变；现有MACOS-CLICK-PREFERENCE-01已覆盖当前默认click路径。本次不新增规则，也不将其证明扩到显式AXPress或所有后台状态。历史AX-25204与picker并存事实保留；未重新调用AXPress来替换其效果未知结论。


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-02-shotcut-open-action-unknown.md`。

[同月目录](INDEX.md)
