---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-pycharm-debug-01-exception-stop-frame"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-286", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-286", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-286"]
---

# PYCHARM-DEBUG-01：异常断点后的 Frames 未确认保留 divide 帧

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 异常断点后divide帧未确认，原验收unknown，未证明SDK缺陷。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 异常断点后divide帧未确认，原验收unknown，未证明SDK缺陷。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 异常On raise原确勾选且有警告，后仅Console/另一轮异常前divide，不能合成异常暂停时Frames满足；排除简单未配置断点的断言。

剩余 · 业务Rerun前后具体异常配置、debugpy警告与暂停语义未闭合。

待验 · 按原异常处帧要求核版本/配置时序；不以正确源码或第二轮StepInto替代验收。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-286`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-286`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-286`。

[相关 · PYCHARM-DEBUG-01：异常断点后的 Frames 未确认保留 divide 帧](I_20261104_src-pycharm-debug-01-exception-stop-frame.md) · [同月目录](INDEX.md)
