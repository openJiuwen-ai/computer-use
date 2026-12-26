---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-qgis-cleanup-01-owned-close-shutdown-stall"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-291", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-291", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-291"]
---

# QGIS-CLEANUP-01：新自有 QGIS 的正常关闭后仍滞留与读取退役

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 正常Quit/Close后仍滞留及读取退役原因未知，精确TERM清理不是正常退出成功。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 正常Quit/Close后仍滞留及读取退役原因未知，精确TERM清理不是正常退出成功。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 正常Quit后仍live，Close AX错误后Save提示、Don'tSave已发，最后inspect超时退役；shutdown sample定位QGIS3D thumbnail多层事件循环，实际以guarded TERM收尾。

剩余 · sample在shutdown而非core，等待条件为何不结束和各关闭意图实际消费未知。

待验 · 归档为应用工作/调度与SDK观察交界的关闭故障；不把TERM计正常Quit或重复已发关闭来探测。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-291`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-291`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-291`。

[相关 · QGIS-CLEANUP-01：新自有 QGIS 的正常关闭后仍滞留与读取退役](I_20261104_src-qgis-cleanup-01-owned-close-shutdown-stall.md) · [同月目录](INDEX.md)
