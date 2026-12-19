---
topics: ["action-receipts", "agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-TRANSPORT-01-bridge-record-retention.md"]
---

# VMRUN-TRANSPORT-01：SSH MCP 客户端桥重连覆盖回执，TTY长行导致请求未到达MCP

原始问题快照 `VMRUN-TRANSPORT-01-bridge-record-retention`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：环境/证据保全问题；后续桥已分配独立session文件名并记录原request，TTY长行修复待验证。SDK原日志和首会话图可恢复，原覆盖事实保留。

D16-001 桥每次index从1开始且使用同一目录；执行者超长JSON超过PTY行限制后中断重连，mcp-001至009被第二会话同名文件覆盖。原首会话 project execution_start/observation/image_output 日志仍在客体，调度已归档两份原始jsonl，未丢失SDK原调用。超长请求未进入MCP，无SDK输入；等待/中断是单独成本，不能计为正常首次输入。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-TRANSPORT-01-bridge-record-retention.md`。

[同月目录](INDEX.md)
