---
topics: ["window-observation", "build-runtime", "performance"]
relations:
  related: ["I_20261104_src-rp-qgis-setup-01-startup-read-deadline"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-308", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-308", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-308"]
---

# RP-QGIS-SETUP-01：QGIS 首次启动观察超时，随后实例可用

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · QGIS原30秒耗在launch内的子阶段原因未记录，unknown后重复启动另卡已修不关闭本条。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · QGIS原30秒耗在launch内的子阶段原因未记录，unknown后重复启动另卡已修不关闭本条。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 原30秒耗尽在launch_application execute12，尚未进surfaces/nodes/capture，排除展示阶段；unknown后会再launch状态丢失已独立修验，原演员并未重启。

剩余 · 原NSWorkspace回调/registration/finished各时点未采，首次deadline原因仍未知。

待验 · 把启动耗时与已修unknown不重放机制分开，不从finishedLaunching文档可能性猜旧根因或重跑绿色启动。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-308`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-308`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-308`。

[相关 · RP-QGIS-SETUP-01：QGIS 首次启动观察超时，随后实例可用](I_20261104_src-rp-qgis-setup-01-startup-read-deadline.md) · [同月目录](INDEX.md)
