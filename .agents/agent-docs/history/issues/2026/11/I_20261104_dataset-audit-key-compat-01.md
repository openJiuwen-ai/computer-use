---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-key-compat-01-modified-payload-stateful-consumer"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-202", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-202", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-202"]
---

# KEY-COMPAT-01：payload-only修饰键候选在Blender未实现预期全选

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 当前默认CtrlA真实全选绿，但旧payload-only/legacy负例原因未定，拒绝候选未采用。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 当前默认CtrlA真实全选绿，但旧payload-only/legacy负例原因未定，拒绝候选未采用。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待归因

责任归属 · 混合

证据范围 · 部分确定

结论 · 当前默认ctrlA已逐事件消费并由灰色选区/Left折叠确认全选，仪器错误曾阻断UI；旧payload-only缺modifier状态链有静态风险，但旧默认也曾无高亮，不能单归候选。

剩余 · 旧两轮是否已经灰色全选/真实receiver或WM状态未实采，当前绿不能抹去。

待验 · 保持payload-only不采用与stateful-consumer回归，旧归因保留；不以文本不变或非蓝色判全选失败。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-202`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-202`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-202`。

[相关 · KEY-COMPAT-01：payload-only修饰键候选在Blender未实现预期全选](I_20261104_src-key-compat-01-modified-payload-stateful-consumer.md) · [同月目录](INDEX.md)
