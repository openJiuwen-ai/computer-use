---
topics: ["target-binding"]
relations:
  related: ["I_20261028_src-diverse-read-01-windowless-selector-expired"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-128", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-128"]
---

# 发现流程在已知进程失效后仍发布旧运行实例

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待解决

结论 · 过期进程仍发布的发现机制候选已完成离线验证，要求的实机复验仍未闭环。

## 对开放项的分级

状态 · 待解决

项目优先级 · P3

处置 · 已确认项目问题

范围 · 发现流程已获进程失效事实后仍发布旧selector的真实生命周期验收

依据 · 同次发现已明确拒绝旧selector却仍将其作为可选运行实例交付，正确选择后又失败，需重新发现或正常重开；不是原根引用保护错误。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-128`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-128`。

[相关 · DIVERSE-READ-01：发现流程在已知进程失效后仍发布旧运行实例](../10/I_20261028_src-diverse-read-01-windowless-selector-expired.md) · [同月目录](INDEX.md)
