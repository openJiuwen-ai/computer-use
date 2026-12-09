---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-ardour-pointer-02-edit-tab-unprepared"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-15", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-15", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-15"]
---

# ARDOUR-POINTER-02：正常Mixer图中Edit切换两次请求未派发

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 通用准备子机制已修，但原key-only分支条件和首效仍缺验收。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 通用准备子机制已修，但原key-only分支条件和首效仍缺验收。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 未定

证据范围 · 部分确定

结论 · 两次Edit切换在请求运输前因准备不可用停止，原有前序停止/恢复/保存已发；不存在这两次鼠标发送后应用不消费的证据。

剩余 · 旧selected route为何未就绪、是否有正确key/window证据及当时实际遮挡仍缺。

待验 · 定向核旧prepare/query事实，区分合法遮挡与过严准备；不能按相同错误文本继承其他修复。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-15`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-15`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-15`。

[相关 · ARDOUR-POINTER-02：正常Mixer图中Edit切换两次请求未派发](I_20261104_src-ardour-pointer-02-edit-tab-unprepared.md) · [同月目录](INDEX.md)
