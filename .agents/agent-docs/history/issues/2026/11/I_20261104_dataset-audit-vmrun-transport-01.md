---
topics: ["action-receipts", "agent-integration"]
relations:
  related: ["I_20261209_src-vmrun-transport-01-bridge-record-retention"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-459"]
---

# VMRUN-TRANSPORT-01：SSH MCP 客户端桥重连覆盖回执，TTY长行导致请求未到达MCP

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 已解决

结论 · 桥的session独立命名、原request保全和TTY noncanonical均已修正，18013字节/6000 Unicode字符单行传输实测通过且后续采用。旧首桥像素被覆盖无法恢复是保留的历史证据限制，不冒称补回，也不把已修机制继续计作当前待修。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-459`。

[相关 · VMRUN-TRANSPORT-01：SSH MCP 客户端桥重连覆盖回执，TTY长行导致请求未到达MCP](../12/I_20261209_src-vmrun-transport-01-bridge-record-retention.md) · [同月目录](INDEX.md)
