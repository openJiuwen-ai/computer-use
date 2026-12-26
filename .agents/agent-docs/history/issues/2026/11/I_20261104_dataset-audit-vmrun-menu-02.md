---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-vmrun-menu-02-fiji-viewer-menu-route"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-445", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-445", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-445"]
---

# VMRUN-MENU-02：Fiji3DViewer隐藏菜单元素路线不可用

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · Surface.click及FromImage语义press已修复并集成5258a7bc，但同卡旧显式pick及applicationMenu/初态拒绝范围未独立验证，整卡仅部分闭环。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · Surface.click及FromImage语义press已修复并集成5258a7bc，但同卡旧显式pick及applicationMenu/初态拒绝范围未独立验证，整卡仅部分闭环。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 当前唯一AXPick菜单普通click被漏识别已修验，FromImage显式press可用；旧applicationMenu误分类和显式pick拒绝是独立残余，不同意图不能共用新click证明。

剩余 · 旧pick原始资格/准备及初态拒绝内因尚未逐个核定。

待验 · 保留当前5258修复与旧显式动作范围，不重跑已绿Surface或因同菜单文字合并Analyze身份案。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-445`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-445`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-445`。

[相关 · VMRUN-MENU-02：Fiji3DViewer隐藏菜单元素路线不可用](I_20261104_src-vmrun-menu-02-fiji-viewer-menu-route.md) · [同月目录](INDEX.md)
