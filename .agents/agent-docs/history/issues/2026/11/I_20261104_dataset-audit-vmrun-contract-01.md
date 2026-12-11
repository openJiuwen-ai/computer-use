---
topics: ["architecture"]
relations:
  related: ["I_20261104_src-vmrun-contract-01-github-stash-branch-scope"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-422", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-422", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-422"]
---

# VMRUN-CONTRACT-01：GitHub Desktop 分支暂存范围与指定恢复顺序

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 最终文件/分支结果正确，但是否必须在release直接Restore与应用暂存范围的合同解释未定，正常替代步骤不构成SDK修复。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 最终文件/分支结果正确，但是否必须在release直接Restore与应用暂存范围的合同解释未定，正常替代步骤不构成SDK修复。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 应用与任务合同

证据范围 · 已确认

结论 · GitHub Desktop暂存UI在main才有Restore，模型实际先main Restore再Bring changes到release；最终内容/stash正确与原指定release直接恢复顺序不同，非SDK改分支。

剩余 · 是否有该版本其它正常UI满足原严格流程尚未核。

待验 · 明确允许等价结果或要求严格步骤的合同，并按实际顺序评分，不把替代流程计SDK修复。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-422`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-422`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-422`。

[相关 · VMRUN-CONTRACT-01：GitHub Desktop 分支暂存范围与指定恢复顺序](I_20261104_src-vmrun-contract-01-github-stash-branch-scope.md) · [同月目录](INDEX.md)
