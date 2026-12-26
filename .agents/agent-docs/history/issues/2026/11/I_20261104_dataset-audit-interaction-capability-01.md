---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-interaction-capability-01-modifier-click"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-191", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-191", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-191"]
---

# INTERACTION-CAPABILITY-01：公开修饰键点击表达能力

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 修饰键点击仍是能力需求候选，尚未确认需要新增API或现有执行缺陷。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 修饰键点击仍是能力需求候选，尚未确认需要新增API或现有执行缺陷。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 项目接口

证据范围 · 已确认

结论 · 公开ClickOption只有button/count，不能原子表达Shift+click且pressKey不保留跨调用modifier生命周期；是明确能力缺口/需求候选，非已证既有click实现漏发Shift。

剩余 · 是否必须新增接口而无现有正常操作可表达，尚需真实任务证明。

待验 · 按元素修饰点击最小语义评估，先保留应用已有多选替代；不暴露私有注入或持键生命周期拼接。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-191`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-191`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-191`。

[相关 · INTERACTION-CAPABILITY-01：公开修饰键点击表达能力](I_20261104_src-interaction-capability-01-modifier-click.md) · [同月目录](INDEX.md)
