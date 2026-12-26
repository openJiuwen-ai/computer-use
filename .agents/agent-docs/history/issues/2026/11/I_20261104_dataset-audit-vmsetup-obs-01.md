---
topics: ["input-routing", "window-observation"]
relations:
  related: ["I_20261104_src-vmsetup-obs-01-desktop-capture-input-readiness"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-481", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-481", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-481"]
---

# VMSETUP-OBS-01：虚拟机桌面观察不可用于输入时的 Computer 级键盘准备

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 准备期capture observation-only和Computer输入零派发事实仍缺before因果，稳定图后的原Computer输入当时未验证；后续机制修复/正例不能自动关闭旧准备样本。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 准备期capture observation-only和Computer输入零派发事实仍缺before因果，稳定图后的原Computer输入当时未验证；后续机制修复/正例不能自动关闭旧准备样本。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 桌面capture observation-only时Computer键被拒，App HID键可用、后有稳定图；三次ParaView准备只有after相同，无before census，不能说明VM全局键盘不可用。

剩余 · 真实窗口变化与旧全局census误阻挡贡献未区分。

待验 · 关联460已修通用机制但保留旧unknown，稳定图后未测不能虚报首效或失败。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-481`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-481`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-481`。

[相关 · VMSETUP-OBS-01：虚拟机桌面观察不可用于输入时的 Computer 级键盘准备](I_20261104_src-vmsetup-obs-01-desktop-capture-input-readiness.md) · [同月目录](INDEX.md)
