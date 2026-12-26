---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-diverse-write-02"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-131", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-131", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-131"]
---

# Numbers 跨表元素点击未改变选择

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 跨表Cell已修，AXTable容器点击仍未知，整条只算部分解决。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 跨表Cell已修，AXTable容器点击仍未知，整条只算部分解决。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 跨表E1的AXCell普通click误用AXPress已独立修验；余下AXTable中心命中子Cell，表对象选择与子格选择不同，不能共用Cell修复。

剩余 · 原Table AXPress后没有同次整树selected，容器主动作与表手柄语义尚未对齐。

待验 · 分别定义Table.click可观察效果与合法手柄/子格对照，不能把中心子格当安全表对象目标。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-131`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-131`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-131`。

[相关 · DIVERSE-WRITE-02：Numbers 跨表元素点击未改变选择](I_20261104_src-diverse-write-02.md) · [同月目录](INDEX.md)
