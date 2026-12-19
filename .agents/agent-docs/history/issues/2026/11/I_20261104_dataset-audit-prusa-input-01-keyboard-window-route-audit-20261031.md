---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-prusa-input-01-keyboard-window-route-audit-20261031"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-275", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-275", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-275"]
---

# PRUSA-INPUT-01：键盘窗口路线离线核对增量

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 键盘窗口路线离线增量明确无行为修复，原当时接收链仍未确认。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 键盘窗口路线离线增量明确无行为修复，原当时接收链仍未确认。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 原Desktop focusedWindow已知→nil只可由源码分支推断；后暖诊断真实AXcannotComplete复现并另以准入预算机制修验。两次具体窗口/原query耗时不同，不能逐因追认原070。

剩余 · 历史原setter/耗时缺失，原Height核心与setup GoTo未确认是不同范围。

待验 · 关联已修预算主卡并保留历史窄缺口；不重复计修复，不以后台App输入合法就误判全局错投。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-275`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-275`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-275`。

[相关 · PRUSA-INPUT-01：键盘窗口路线离线核对增量](I_20261104_src-prusa-input-01-keyboard-window-route-audit-20261031.md) · [同月目录](INDEX.md)
