---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-audacity-input-01-audacity-filename-partial"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-18", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-18", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-18"]
---

# AUDACITY-INPUT-01：Audacity导出文件名每次只输入一个字符后partial

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 文件名首次partial仍在，原接收链根因未证，holdout边界保留。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 文件名首次partial仍在，原接收链根因未证，holdout边界保留。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 跨层兼容

证据范围 · 已确认

结论 · 原及当前合法编辑初态下App文字输入都只消费首字符，随后同窗AX接收者变为不同对象；首字符实际发送、后续正文被连续性guard阻止。属于Audacity接收链与SDK定向连续输入的确定兼容缺口。

剩余 · 尚不能确定Qt内部焦点改变是应用状态还是派发/采样交互所致，不能称guard误判；键码/settle两个实验轴均已反证，原生selected-text插入能力也确为false。

待验 · 保留guard与partial，围绕稳定接收者/选路的一般机制研究；原App问题不继承独立Element插入的遗留结论，不再重复已反证的微探针。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-18`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-18`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-18`。

[相关 · AUDACITY-INPUT-01：Audacity导出文件名每次只输入一个字符后partial](I_20261104_src-audacity-input-01-audacity-filename-partial.md) · [同月目录](INDEX.md)
