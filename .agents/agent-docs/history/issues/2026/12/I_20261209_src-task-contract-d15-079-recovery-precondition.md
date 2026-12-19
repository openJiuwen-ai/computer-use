---
topics: ["preview", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D15-079-recovery-precondition.md"]
---

# TASK-CONTRACT-D15-079：未定义半径不等同于空预览和导出失败

原始问题快照 `TASK-CONTRACT-D15-079-recovery-precondition`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：任务合同已修正；原探测保留，完整修复任务待复验。

原 D15-079 输入为 difference(){ cube([20,30,40],center=true); cylinder(h=50,r=r,center=true); }，没有定义 r。development-40 中 OpenSCAD 2021.01 对原样脚本显示未知变量警告，但仍显示实体、完成 CGAL 渲染并导出 STL。原任务的“预览为空、无法导出”前提与该场景不符；该次 targeted probe 按停止条件没有修复脚本，不能作为修复通过。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D15-079-recovery-precondition.md`。

[同月目录](INDEX.md)
