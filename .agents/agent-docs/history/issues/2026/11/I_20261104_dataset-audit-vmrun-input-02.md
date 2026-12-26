---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-vmrun-input-02-trackmate-effective-threshold"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-440", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-440", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-440"]
---

# VMRUN-INPUT-02：TrackMate阈值字段AX10与正式运行0不一致

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 当前原Threshold替换→Next链已正式检测到10.0且无新补丁，但文字和Next两处内部路线均与旧例不同，旧AX10/实际0的单轴原因仍未确认。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 当前原Threshold替换→Next链已正式检测到10.0且无新补丁，但文字和Next两处内部路线均与旧例不同，旧AX10/实际0的单轴原因仍未确认。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 跨层兼容

证据范围 · 部分确定

结论 · 旧AX10与正式threshold0不同；控件正式配置模型在action/focusLost提交读取，当前AXSelectedText＋physicalNext能得threshold10，二路线同时改变。

剩余 · 旧是文本提交未触发、旧AXPress Next语义还是其它状态未能单轴定位。

待验 · 区分显示值与正式参数，沿输入/按钮提交边界定因；不在typeText中偷偷追加Return或据当前绿追认旧因。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-440`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-440`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-440`。

[相关 · VMRUN-INPUT-02：TrackMate阈值字段AX10与正式运行0不一致](I_20261104_src-vmrun-input-02-trackmate-effective-threshold.md) · [同月目录](INDEX.md)
