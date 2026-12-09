---
topics: ["input-routing", "agent-integration"]
relations:
  related: ["I_20261104_src-control-input-01-desktop-interference-evidence"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-97", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-97", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-97"]
---

# [macOS] CONTROL-INPUT-01：macOS 人工操作与 Agent 输入干扰的事件归因

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 资源审计机制已解决，但用户报告的具体键鼠干扰事件仍未归因，整条不关闭。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 资源审计机制已解决，但用户报告的具体键鼠干扰事件仍未归因，整条不关闭。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 未定

证据范围 · 证据不足

结论 · 审计机制已验证，但用户原干扰没有发生时间、应用、调用或驱动版本，不能用26定向/7全局历史统计替代具体事件。

剩余 · 无法区分原全局写入、前台准备、人工切换和应用自身焦点变化。

待验 · 仅在新具体事件用已有逐副作用审计串联目标/前台/接收者与真实效果；不把审计已修等同原干扰已解决。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-97`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-97`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-97`。

[相关 · \[macOS\] CONTROL-INPUT-01：macOS 人工操作与 Agent 输入干扰的事件归因](I_20261104_src-control-input-01-desktop-interference-evidence.md) · [同月目录](INDEX.md)
