---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-media-state-02-reaper-menu-reference-expired"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-232", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-232", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-232"]
---

# MEDIA-STATE-02：复用已过期的菜单元素引用，改取新菜单后继续

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 旧菜单引用被拒和fresh恢复已证，但是否SDK错误过期或模型误用尚不确定。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 旧菜单引用被拒和fresh恢复已证，但是否SDK错误过期或模型误用尚不确定。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 原line90先read Actions再解析817即expired、click未调用，0派发；新菜单恢复只证明后态可用。

剩余 · 旧引用为何过期及read是否替换/销毁菜单未对齐，不能指责模型无视明确提示。

待验 · 核原引用交付/失效时点和菜单原生生命周期，不把正常重建与SDK过期混为一谈。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-232`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-232`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-232`。

[相关 · MEDIA-STATE-02：复用已过期的菜单元素引用，改取新菜单后继续](I_20261104_src-media-state-02-reaper-menu-reference-expired.md) · [同月目录](INDEX.md)
