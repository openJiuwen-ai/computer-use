---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-cura-observe-01-printer-choice-details"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-100", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-100", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-100"]
---

# CURA-OBSERVE-01 S3 radio choice and S5 details disagree

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · S3选中与S5详情冲突已在原生层存在且被忠实交付，具体原因未证。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · S3选中与S5详情冲突已在原生层存在且被忠实交付，具体原因未证。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 跨层兼容

证据范围 · 已确认

结论 · 正确S3对象AXPress后原生AXValue从0变1/S5变0，名称与实际配置却仍S5，公共展示忠实；是AX动作/状态与应用业务消费不一致的已证边界，非SDK丢值或模型选错S3。

剩余 · 动作只toggle状态还是内部业务未消费未记录，不能直接宣称Cura唯一责任。

待验 · 评估动作语义和可观察业务确认；不据status0/重复AXPress名重放或强改通用选择。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-100`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-100`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-100`。

[相关 · CURA-OBSERVE-01 S3 radio choice and S5 details disagre…](I_20261104_src-cura-observe-01-printer-choice-details.md) · [同月目录](INDEX.md)
