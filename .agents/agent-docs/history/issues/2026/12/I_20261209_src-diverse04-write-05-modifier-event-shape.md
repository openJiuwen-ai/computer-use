---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-05-modifier-event-shape.md"]
---

# DIVERSE04-WRITE-05: modifier transitions encoded as ordinary key events

原始问题快照 `DIVERSE04-WRITE-05-modifier-event-shape`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：独立事件合同子缺陷已确认；实现已修、自动验证中、待冻结/实机。DIVERSE04-WRITE-04数字字段整体问题仍待归因，不因本项修复关闭。

源码Input.keyEvents过去对ctrl/shift/alt/super均分配keyDown/keyUp。Apple本机CoreGraphics CGEventSource.h:148与flagsChanged官方文档明确modifier转换为flagsChanged（按与放）。这不是仅因Cua表现而猜测；当前helper e798d6静态结果也采用flagsChanged，但实际数字测试分支未知。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-05-modifier-event-shape.md`。

[同月目录](INDEX.md)
