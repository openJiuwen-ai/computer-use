---
topics: ["build-runtime", "verification"]
relations:
  related: ["I_20261104_src-vmsetup-keepass-01-single-instance-handoff"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-478", "cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-478", "cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-478"]
---

# VMSETUP-KEEPASS-01：测试启动请求未隔离 KeePassXC 单实例

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 待归因

结论 · 新自有KeePass实例隔离配置已两次验证并正常退出，但首次open-n可能向旧实例IPC转交的实际UI影响仍明确未知，不能以新隔离成功倒填旧现场。

## 对开放项的分级

状态 · 待归因

处置 · 待归因，正式P级待定

范围 · 新自有KeePass实例隔离配置已两次验证并正常退出，但首次open-n可能向旧实例IPC转交的实际UI影响仍明确未知，不能以新隔离成功倒填旧现场。

依据 · 项目责任或剩余范围尚未确认，不能把单次失败、当前正例或旧子范围的优先级作为整卡正式P级。

待验 · 新实例隔离已修正，但首次open-n是否向旧实例转交请求仍未知；先界定旧实例影响。该启动是环境准备行为，不能直接归为SDK错投。

## 后续归因

状态 · 待解决

责任归属 · 环境与参考工具

证据范围 · 已确认

结论 · 测试准备误把open-n当作应用自身单实例隔离，应用未生成新进程；构造前独立配置SingleInstance=false后两次新PID/新库路径均验证，根因属于测试启动隔离，不是SDK向旧PID投递GUI输入。

剩余 · 首次IPC是否改变旧UI仍未知，身份不变不能证明界面不变；不为补清理触旧库。

待验 · 保留旧影响待确认及已证新隔离方案，后续准备复用独立配置/新PID证明；不与原Element选择问题合并。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-478`、`cua-dataset:reports/2026-11-04-open-issue-priorities/issues.csv#row-478`、`cua-dataset:reports/2026-11-04-unattributed-review/issues.csv#row-478`。

[相关 · VMSETUP-KEEPASS-01：测试启动请求未隔离 KeePassXC 单实例](I_20261104_src-vmsetup-keepass-01-single-instance-handoff.md) · [同月目录](INDEX.md)
