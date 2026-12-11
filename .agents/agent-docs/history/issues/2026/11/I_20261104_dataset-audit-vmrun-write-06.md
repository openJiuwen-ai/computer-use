---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-vmrun-write-06-goto-command-paste-no-effect"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-466", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-466", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-466"]
---

# VMRUN-WRITE-06：原Go To字段的Select All与粘贴派发后无效果

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 原Go To Select All与paste均有定向派发但无效果事实，presenter/service命令消费与剪贴板恢复时序尚未区分；不继承WRITE-01文字partial或其他paste修复。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 原Go To Select All与paste均有定向派发但无效果事实，presenter/service命令消费与剪贴板恢复时序尚未区分；不继承WRITE-01文字partial或其他paste修复。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 跨层兼容

证据范围 · 已确认

结论 · 正确原GoTo字段插入paste及独立SelectAll都已证完整service运输但值/选区无变；新例同scope/focus也无效果。是已证命令/剪贴板与service消费者的兼容缺口，非把paste误当replace。

剩余 · 实际AppKit command消费/剪贴板读取/接收链哪项失配未采，固定500ms恢复不等于消费确认；组合新例不能拆两个独立首效。

待验 · 在键盘窗口命令/剪贴板事务与receiver合同取证，不把静态文档直接推为必须改投presenter，也不未知后换路重放。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-466`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-466`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-466`。

[相关 · VMRUN-WRITE-06：原Go To字段的Select All与粘贴派发后无效果](I_20261104_src-vmrun-write-06-goto-command-paste-no-effect.md) · [同月目录](INDEX.md)
