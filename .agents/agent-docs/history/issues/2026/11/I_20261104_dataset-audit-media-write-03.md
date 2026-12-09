---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-media-write-03-open-panel-horizontal-scroll"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-235", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-235", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-235"]
---

# MEDIA-WRITE-03: Open panel offscreen item click stalls during scrolling

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 若干独立service/曝光机制虽已修，原OpenPanel滚动停滞历史归因仍未整体确认。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 若干独立service/曝光机制虽已修，原OpenPanel滚动停滞历史归因仍未整体确认。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 旧横滚bar0→1已暴露目标但准备报告无进展；当前独立慢读回、service wheel/click三个机制已各修且完整Element链绿。

剩余 · 旧每次viewport读回时序和具体receiver无记录，不能断言其与现三机制一一对应。

待验 · 保留已验机制与历史归因两栏，不重复绿色完整链或放宽暴露/身份条件。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-235`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-235`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-235`。

[相关 · MEDIA-WRITE-03: Open panel offscreen item click stalls…](I_20261104_src-media-write-03-open-panel-horizontal-scroll.md) · [同月目录](INDEX.md)
