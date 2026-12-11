---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-cura-menu-02-file-geometry-hit-unconfirmed"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-99", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-99", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-99"]
---

# CURA-MENU-02：窗口内 File 菜单元素的命中几何未确认

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · File原元素命中只得sibling/窗口，视觉坐标可用；原生提供方/命中缺口原因未知，无遗留评估或补丁。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · File原元素命中只得sibling/窗口，视觉坐标可用；原生提供方/命中缺口原因未知，无遗留评估或补丁。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 跨层兼容

证据范围 · 已确认

结论 · 同原File中心及候选点在后台/前台、应用/system-wide AX均命中disabled sibling或窗口而非目标；同点坐标点击真实展开File，排除纯搜索超时和仅需激活。

剩余 · Qt为何给此命中未知，尚无可安全证明sibling就是目标接收者的关联。

待验 · 按元素几何与实际接收控件映射兼容缺口处理；保留坐标绕行及必要身份边界，不增加App名称特判。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-99`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-99`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-99`。

[相关 · CURA-MENU-02：窗口内 File 菜单元素的命中几何未确认](I_20261104_src-cura-menu-02-file-geometry-hit-unconfirmed.md) · [同月目录](INDEX.md)
