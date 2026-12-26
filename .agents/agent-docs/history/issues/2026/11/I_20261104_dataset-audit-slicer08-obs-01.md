---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-slicer08-obs-01-stale-slicer-capture"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-347", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-347", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-347"]
---

# SLICER08-OBS-01 — Slicer image conflicts with current AX scene

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 前台恢复后树图一致，但旧后台重绘或截图新鲜度的实际原因未确认；恢复成功不是机制修复。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 前台恢复后树图一致，但旧后台重绘或截图新鲜度的实际原因未确认；恢复成功不是机制修复。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · Cua与项目均曾给旧scene像素而AX已新scene，零输入；之后手动置前且其它租约释放后恢复，不能单独定截图缓存或后台不重绘。

剩余 · 缺同刻实际屏幕/窗口render时间和采集源对照，原新鲜度责任未明。

待验 · 新样本对齐图/AX/前台时点，保留冲突，不因前台后绿称已修或直接把图标当前。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-347`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-347`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-347`。

[相关 · SLICER08-OBS-01 — Slicer image conflicts with current …](I_20261104_src-slicer08-obs-01-stale-slicer-capture.md) · [同月目录](INDEX.md)
