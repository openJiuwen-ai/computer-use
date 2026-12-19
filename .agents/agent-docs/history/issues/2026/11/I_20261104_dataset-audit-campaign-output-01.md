---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-campaign-output-01-knime-prediction-column-name"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-89", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-89", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-89"]
---

# CAMPAIGN-OUTPUT-01: D16-062 预测输出列名与公开要求不同

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 预测输出列名偏差仍待最终归因，未证明SDK输入缺陷。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 预测输出列名偏差仍待最终归因，未证明SDK输入缺陷。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 模型与验收

证据范围 · 已确认

结论 · 公开要求Prediction(y)，实际沿用KNIME默认Prediction (y)，独立产物可直接对比，数值正确不满足列名字面合同；无证据SDK改写列名。

剩余 · 未证明是漏改名还是未核验最终产物的具体模型步骤。

待验 · 在任务产物验证中核对精确表头；保持原fail，不事后改归档或放宽期望。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-89`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-89`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-89`。

[相关 · CAMPAIGN-OUTPUT-01: D16-062 预测输出列名与公开要求不同](I_20261104_src-campaign-output-01-knime-prediction-column-name.md) · [同月目录](INDEX.md)
