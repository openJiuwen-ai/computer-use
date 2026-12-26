---
topics: ["target-binding"]
relations:
  related: ["I_20261104_src-calib-read-01-finder-rename-stale", "I_20261104_src-calib-state-01-finder-rename-surface"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-53", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-53", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-53"]
---

# Finder 新建文件夹命名窗口失效

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 两份归并源卡都保留命名窗口失效原因未知，Return恢复不关闭原问题。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 两份归并源卡都保留命名窗口失效原因未知，Return恢复不关闭原问题。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · Finder曾真实声明AXWindows/window59/nativeWindow=true，而同surface对象AXRole为TextField且AXWindow缺失；后续目录不再含旧surface，模型await错误延迟后才提交。现有事实不足以证明SDK错误退休或控件始终存活。

剩余 · 缺少延迟期间原句柄存活和目录成员时序，不能用后来的新命名框代替旧对象。

待验 · 保留正常旧引用拒绝与异常窗口声明两范围；有新复现时对照同句柄角色/窗口目录及生命周期。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-53`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-53`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-53`。

[相关 · CALIB-READ-01 Finder 新建文件夹命名窗口失效](I_20261104_src-calib-read-01-finder-rename-stale.md) · [相关 · CALIB-STATE-01：Finder命名字段所属临时窗口身份随后退休](I_20261104_src-calib-state-01-finder-rename-surface.md) · [同月目录](INDEX.md)
