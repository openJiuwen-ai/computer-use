---
topics: ["input-routing", "window-observation"]
relations:
  related: ["I_20261104_src-ardour-pointer-01-tempo-doubleclick-partial"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-14", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-14", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-14"]
---

# ARDOUR-POINTER-01：速度双击返回partial，但随后观察Tempo编辑窗已打开

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 双击partial与随后编辑窗打开并存，派发/消费原因未确定。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 双击partial与随后编辑窗打开并存，派发/消费原因未确定。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 未定

证据范围 · 部分确定

结论 · 原双击只发第一组move/down/up，第二次down未发，cleanup完整；partial忠实表示运输进度，后态Tempo窗打开。

剩余 · 拒绝当刻的实际遮挡窗口未记录，尚不能证明是新Tempo覆盖还是SDK点/窗口校验偏差。

待验 · 只补对应时点窗口命中事实；不把partial当零效果，也不为完成双击向新弹窗补第二组。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-14`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-14`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-14`。

[相关 · ARDOUR-POINTER-01：速度双击返回partial，但随后观察Tempo编辑窗已打开](I_20261104_src-ardour-pointer-01-tempo-doubleclick-partial.md) · [同月目录](INDEX.md)
