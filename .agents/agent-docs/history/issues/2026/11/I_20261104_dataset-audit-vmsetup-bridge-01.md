---
topics: ["agent-integration"]
relations:
  related: ["I_20261104_src-vmsetup-bridge-01-session-handle-not-process-id"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-472"]
---

# VMSETUP-BRIDGE-01：工具会话 handle 被误当作宿主进程 PID

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 已解决

结论 · 已纠正将工具session handle当OS PID的取证口径，改用精确Python argv和真实身份扫描；旧数字ps不能证明bridge身份，原有效close/noSDK及GUI结果分别保留。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-472`。

[相关 · VMSETUP-BRIDGE-01：工具会话 handle 被误当作宿主进程 PID](I_20261104_src-vmsetup-bridge-01-session-handle-not-process-id.md) · [同月目录](INDEX.md)
