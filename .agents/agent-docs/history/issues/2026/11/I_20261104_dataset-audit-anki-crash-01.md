---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-anki-crash-01-browser-model-reset-accessibility"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-3", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-3", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-3"]
---

# ANKI-CRASH-01 — Anki Browser设置到期后的崩溃

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 应用崩溃已被Apple报告确认，尚不能归因到SDK或应用机制。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 应用崩溃已被Apple报告确认，尚不能归因到SDK或应用机制。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 应用或系统

证据范围 · 已确认

结论 · Apple IPS把异常终止定位在Anki进程的Qt Cocoa无障碍对象销毁链，紧接Browser树模型reset/setModel；是应用/框架崩溃，不是SDK异常被误报为应用退出。

剩余 · 具体Qt版本、对象引用失衡点及SDK合法AX查询是否触发该上游缺陷仍未知，不认定SDK错投或复用ParaView根因。

待验 · 按Anki/Qt生命周期兼容问题处理，先固定安装库身份和原异常信息；评估正常无正文观察路线能否绕过，再决定SDK兼容或上游报告。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-3`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-3`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-3`。

[相关 · ANKI-CRASH-01 — Anki Browser设置到期后的崩溃](I_20261104_src-anki-crash-01-browser-model-reset-accessibility.md) · [同月目录](INDEX.md)
