---
topics: ["action-receipts", "input-routing", "window-observation"]
relations:
  related: ["I_20261104_src-diverse04-write-02-second-window-close-click"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-143", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-143", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-143"]
---

# DIVERSE04-WRITE-02: second-window sidebar click dispatched but did not close

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 第二窗close已派发却未关闭原因未知，激活续行修复不覆盖该消费失败。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 第二窗close已派发却未关闭原因未知，激活续行修复不覆盖该消费失败。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 跨层兼容

证据范围 · 部分确定

结论 · 旧第二窗点击定向已发但仅见close焦点矩形；AXActive=yes/AXFocused=true不足证明真实key。当前inactive-first-click独立缺口已修验，不能覆盖旧AXActive=yes且外屏分支。

剩余 · 旧实际first responder和首次点击消费链未记录；synthetic通知必要性仍是假设。

待验 · 保留旧窗口/负坐标/保护前台范围，仅对新增同态失败采原准备Plan和实际接收，不强制SPI或补点击。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-143`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-143`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-143`。

[相关 · DIVERSE04-WRITE-02: second-window sidebar click dispat…](I_20261104_src-diverse04-write-02-second-window-close-click.md) · [同月目录](INDEX.md)
