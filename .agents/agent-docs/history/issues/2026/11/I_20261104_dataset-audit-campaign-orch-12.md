---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-campaign-orch-12-initialized-actor-lifecycle-interruption"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-87", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-87", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-87"]
---

# CAMPAIGN-ORCH-12：初始化后操作者及桥接会话不再存在

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 操作者/桥消失与服务错误的生命周期原因未确认，运维恢复不等于根因解决。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 操作者/桥消失与服务错误的生命周期原因未确认，运维恢复不等于根因解决。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

## 后续归因

状态 · 待解决

责任归属 · 执行编排与服务

证据范围 · 已确认

结论 · 初始化成功后操作者和实际桥进程均消失、native及input为零；同期发布进程消失及Bad Request属于会话/服务生命周期。另一次相对路径进程筛选是假阴性，不能据此重启。

剩余 · 内部退出原因和PTY/reset ACK缺失；Code05/06有各自终态，不合并为同一SDK错误。

待验 · 维护实际owner/PID/cwd与请求终态，恢复服务沿用原会话；原异常留作运行故障待处理。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-87`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-87`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-87`。

[相关 · CAMPAIGN-ORCH-12：初始化后操作者及桥接会话不再存在](I_20261104_src-campaign-orch-12-initialized-actor-lifecycle-interruption.md) · [同月目录](INDEX.md)
