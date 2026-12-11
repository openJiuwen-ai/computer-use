---
topics: ["input-routing", "window-observation"]
relations:
  related: ["I_20261104_src-qgis-pointer-03-renderer-popup-visual-click-no-effect"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-293", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-293", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-293"]
---

# QGIS-POINTER-03：新owned renderer popup的准确视觉点击派发后未选择

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 准确HID首效失败与125.7秒晚收件已证，缺core调度/消费机制，无通用补丁。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 准确HID首效失败与125.7秒晚收件已证，缺core调度/消费机制，无通用补丁。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

待验 · 已有准确HID派发而首效未达及后续延迟收件证据，先查实际消费链和延迟副作用，不能因后续界面变化认作原首效。尚未证明输入到错误控件。

## 后续归因

状态 · 待归因

责任归属 · 跨层兼容

证据范围 · 部分确定

结论 · 正确点的HID序列已发送，Qt Cocoa侧也记录了该鼠标，但QWidget popup viewport直到另一次Escape清理时才收到原事件，已把异常定位到原生接收至Qt控件消费的交接区间。

剩余 · core区间缺dispatcher/队列/主线程状态，不能区分应用工作、Qt队列、AX交互或SDK时序；shutdown栈不能替代core栈。

待验 · 最高关注延迟副作用，若有新有区别的证据仅采core被动队列/dispatcher状态；不补键flush、不重放原点击或重复同态绿例。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-293`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-293`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-293`。

[相关 · QGIS-POINTER-03：新owned renderer popup的准确视觉点击派发后未选择](I_20261104_src-qgis-pointer-03-renderer-popup-visual-click-no-effect.md) · [同月目录](INDEX.md)
