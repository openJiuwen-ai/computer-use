---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-vmrun-env-06-fiji-macro-editor-exception"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-432", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-432", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-432"]
---

# VMRUN-ENV-06：Fiji新建宏编辑器出现Java异常

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · Fiji宏编辑器NullPointerException及非自然收尾已保留，应用/环境与SDK影响尚未定界；已有CSV不能证明宏正常完成。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · Fiji宏编辑器NullPointerException及非自然收尾已保留，应用/环境与SDK影响尚未定界；已有CSV不能证明宏正常完成。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 应用或运行环境

证据范围 · 已确认

结论 · 新建宏触发MacroAutoCompletionProvider NullPointerException且Active language None，故障域是Fiji宏编辑器/自动补全；正文后来能Run出Log/Results，截图错误不等于SDK根本不能输入。

剩余 · 具体plugin/依赖或初始化空值来源未从原stack定位；Running终态仍未自然退出。

待验 · 按应用编辑器异常及运行收尾分别核实，不把SIGTERM称自然Run完成或改SDK通用press策略。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-432`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-432`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-432`。

[相关 · VMRUN-ENV-06：Fiji新建宏编辑器出现Java异常](I_20261104_src-vmrun-env-06-fiji-macro-editor-exception.md) · [同月目录](INDEX.md)
