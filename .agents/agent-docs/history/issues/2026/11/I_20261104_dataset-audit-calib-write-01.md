---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-calib-write-01-finder-open-unknown"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-56", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-56", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-56"]
---

# Finder 打开返回未知效果

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · AXOpen报错与实际打开并存，SDK保留unknown正确，提供方内部原因未证。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · AXOpen报错与实际打开并存，SDK保留unknown正确，提供方内部原因未证。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 应用或系统

证据范围 · 已确认

结论 · 新原生窄span明确AXOpen已调用后回-25205且FIRST后态已打开，SDK准确保留unknown并不重放；不可靠回执位于AX提供侧，非SDK把成功码改成错误。

剩余 · 提供侧为何报错未知，旧两案相同内部原因未证。

待验 · 保留效果未知合同；评估回执兼容的可观测确认或上游处理，不把成功后态覆盖原生错误。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-56`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-56`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-56`。

[相关 · CALIB-WRITE-01 Finder 打开返回未知效果](I_20261104_src-calib-write-01-finder-open-unknown.md) · [同月目录](INDEX.md)
