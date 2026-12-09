---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-gimp-drag-01-layer-group-drop-unconfirmed"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-170", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-170", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-170"]
---

# GIMP-DRAG-01 — 完整拖放后图层未归组，后续调整顺序才成功

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 三次拖放未归组已证，应用drop规则/动态列表/派发时序原因未定。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 三次拖放未归组已证，应用drop规则/动态列表/派发时序原因未定。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 五次GIMP拖动均原窗口完整HID及正确App→screen映射、无缺up/重放；三次未归组伴视口移动，改变层顺序后成功，排除简单漏发与坐标常量偏移。

剩余 · 拖动期间inside drop区域/动态行位置/消费时序缺证，同向量一绿一红不能只归方向。

待验 · 只用独立同组/层/视口和单次原拖动对比，先固定真实drop语义，不默认改SDK等待。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-170`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-170`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-170`。

[相关 · GIMP-DRAG-01 — 完整拖放后图层未归组，后续调整顺序才成功](I_20261104_src-gimp-drag-01-layer-group-drop-unconfirmed.md) · [同月目录](INDEX.md)
