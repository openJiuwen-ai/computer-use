---
topics: ["input-routing", "foreground"]
relations:
  related: ["I_20261104_src-shotcut-pointer-01-active-offscreen-panel-preparation"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-341", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-341", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-341"]
---

# SHOTCUT-POINTER-01：Shotcut已激活后原panel物理目的地确认未完成，点击零派发

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 已激活原panel的物理目的地确认曾失败且零派发；当前onScreen正例未覆盖旧offscreen/local触发，不能判定旧守卫冗余或已修复。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 已激活原panel的物理目的地确认曾失败且零派发；当前onScreen正例未覆盖旧offscreen/local触发，不能判定旧守卫冗余或已修复。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 旧NSactivate确实使Shotcut前台，随后原panel exact-destination耗尽零mouse；onScreen=false/ownerForeground=true并存，当前onScreen同点首效。

剩余 · 旧窗口hidden/minimized/Space和真实hitID未记，不能判激活未执行或全部物理点击失效。

待验 · 保留物理不可达原因未知，必要时补现有窗口事实；不强制unhide或删目的地边界。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-341`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-341`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-341`。

[相关 · SHOTCUT-POINTER-01：Shotcut已激活后原panel物理目的地确认未完成，点击零派发](I_20261104_src-shotcut-pointer-01-active-offscreen-panel-preparation.md) · [同月目录](INDEX.md)
