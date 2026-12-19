---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-vmrun-observe-03-fiji-checkbox-state"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-453", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-453", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-453"]
---

# VMRUN-OBSERVE-03：Fiji3DViewer复选框AX与截图状态冲突

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 当前原生24值/无标签与截图勾选冲突，未见SDK raw→facts丢值；源码提供方解释尚非安装运行分支实证，旧D16-044原因也未知。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 当前原生24值/无标签与截图勾选冲突，未见SDK raw→facts丢值；源码提供方解释尚非安装运行分支实证，旧D16-044原因也未知。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 应用或系统

证据范围 · 已确认

结论 · 新独立Fiji多轮batch/direct对24个确切checkbox在原生CFNumber即全0且Title/label缺失，PNG有三项勾选，raw→facts→展示忠实。已定位原生提供侧状态/标签失真，不是Python把on改off。

剩余 · OpenJDK stub/空值回退仅源码支持未实采，旧3DViewer具体状态和采样时间仍不同，不能称安装binary分支已证。

待验 · 按Java/AX提供侧兼容评估可得替代状态与上游问题；不按无标签index配图造值或把当前新样本结论倒写旧调用。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-453`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-453`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-453`。

[相关 · VMRUN-OBSERVE-03：Fiji3DViewer复选框AX与截图状态冲突](I_20261104_src-vmrun-observe-03-fiji-checkbox-state.md) · [同月目录](INDEX.md)
