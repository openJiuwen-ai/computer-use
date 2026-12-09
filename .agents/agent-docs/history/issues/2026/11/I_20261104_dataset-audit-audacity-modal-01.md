---
topics: ["input-routing", "window-observation"]
relations:
  related: ["I_20261104_src-audacity-modal-01-audacity-format-popup-modal"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-21", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-21", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-21"]
---

# AUDACITY-MODAL-01：Audacity可见WAV格式popup坐标点击被modal守卫拒绝，主对话框按键恢复

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · captured坐标子范围已修，原Element派发后无选择效果仍未定位，不能整卡算已解决。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · captured坐标子范围已修，原Element派发后无选择效果仍未定位，不能整卡算已解决。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 项目执行

证据范围 · 已确认

结论 · 剩余Element范围已在当前原API重现：逻辑WAV元素声明AXWindow为Export，实际可见菜单是另一popup；定向事件仍投Export，菜单关闭却未选择。现有后端未取得原叶到真实popup接收端的可用合同。

剩余 · 应用AX所属窗与实际鼠标端点不同不直接等于提供方违规；坐标captured路线已修，不覆盖原Element。

待验 · 在元素点击/原生接收端解析层建立正向popup关系或评估限定遗留；不得按同名或同PID改投，也不把该问题记为模型失败。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-21`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-21`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-21`。

[相关 · AUDACITY-MODAL-01：Audacity可见WAV格式popup坐标点击被modal守卫拒绝，主…](I_20261104_src-audacity-modal-01-audacity-format-popup-modal.md) · [同月目录](INDEX.md)
