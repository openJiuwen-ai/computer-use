---
topics: ["input-routing", "foreground"]
relations:
  related: ["I_20261104_src-vmrun-focus-01-rstudio-console-paste"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-437", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-437", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-437"]
---

# VMRUN-FOCUS-01：RStudio 已声明焦点的Console首次paste无可见效果

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 当前同义后台Console原Element.paste一次首效有完整定向输入审计且无新补丁，旧49ec/012首次无效果原因仍未知，不能以当前正例结案。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 当前同义后台Console原Element.paste一次首效有完整定向输入审计且无新补丁，旧49ec/012首次无效果原因仍未知，不能以当前正例结案。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 跨层兼容

证据范围 · 部分确定

结论 · 原Console paste向同target/window完整post，后台通知/AXMain后无代码，外部click后同paste可见；当前原Element在API内activate后首效，剪贴板恢复独立计。

剩余 · 旧真实responder/命令消费和前台差异的因果未隔离，不能从reportedfocus证明无需准备。

待验 · 保留输入准备兼容线索和当前覆盖；不与typeText值代理混因、不因shared[]省略clipboard事实。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-437`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-437`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-437`。

[相关 · VMRUN-FOCUS-01：RStudio 已声明焦点的Console首次paste无可见效果](I_20261104_src-vmrun-focus-01-rstudio-console-paste.md) · [同月目录](INDEX.md)
