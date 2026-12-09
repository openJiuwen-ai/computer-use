---
topics: ["documentation"]
relations:
  related: ["I_20261104_src-vmsetup-acrobat-01-owned-pdf-window-not-established"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-470", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-470", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-470"]
---

# VMSETUP-ACROBAT-01 — 新PDF文档窗口初态未成立

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 当前新owned Acrobat启动未建立有正尺寸grounded文档窗，环境/应用原因未知；不能归SDK读写失败或算初态已就绪。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 当前新owned Acrobat启动未建立有正尺寸grounded文档窗，环境/应用原因未知；不能归SDK读写失败或算初态已就绪。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 环境前置

证据范围 · 部分确定

结论 · 新AcrobatPro open返回且finishedLaunching=true，但该PID仅零尺寸CG窗/AXWindows unavailable，尚无新PDF工作窗，原Reader操作core0。

剩余 · 未排除关联进程UI、初始化/许可/更新流程，不能把此状态当原Reader缺陷复现或没有AX。

待验 · 取得合法可观察文档初态后再测；不重放open、接受条款或启动试用去猜，保留实际bundle差异。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-470`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-470`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-470`。

[相关 · VMSETUP-ACROBAT-01 — 新PDF文档窗口初态未成立](I_20261104_src-vmsetup-acrobat-01-owned-pdf-window-not-established.md) · [同月目录](INDEX.md)
