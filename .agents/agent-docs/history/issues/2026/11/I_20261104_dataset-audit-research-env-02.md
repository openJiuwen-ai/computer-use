---
topics: ["window-observation", "verification", "performance"]
relations:
  related: ["I_20261104_src-research-env-02-probe-preparation-lifecycle"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-303", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-303", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-303"]
---

# RESEARCH-ENV-02：旧实验夹具缺少退出菜单及参考工具关闭超时

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 新夹具和清理已纠正，但旧Cua关闭超时原因明确未知。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 新夹具和清理已纠正，但旧Cua关闭超时原因明确未知。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 实验夹具与参考工具

证据范围 · 已确认

结论 · 旧夹具无标准Quit/最后窗退出行为，CmdQ无效可由夹具实现解释；V2补齐后准备/清理恢复。后续Cua关闭超时属于另一参考工具范围，不是SDK点击反证。

剩余 · 旧Cua超时的内部原因和当刻关闭结果仍未知。

待验 · 保留旧工具超时供上游核查，夹具统一正常生命周期；不重复未知close或计SDK修复。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-303`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-303`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-303`。

[相关 · RESEARCH-ENV-02：旧实验夹具缺少退出菜单及参考工具关闭超时](I_20261104_src-research-env-02-probe-preparation-lifecycle.md) · [同月目录](INDEX.md)
