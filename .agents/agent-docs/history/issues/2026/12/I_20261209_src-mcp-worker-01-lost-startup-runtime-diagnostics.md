---
topics: ["agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/MCP-WORKER-01-lost-startup-runtime-diagnostics.md"]
---

# MCP-WORKER-01：MCP worker 退出丢失导入错误与退出状态

原始问题快照 `MCP-WORKER-01-lost-startup-runtime-diagnostics`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：项目诊断缺陷已修复并集成 da274c73；真实生产入口及组合回归通过。实际 Windows Job／Store alias 仍待 Windows 实机复验。

本轮现场事实由协调者提供：worker-01 宿主 ENOSPC 后，客体部署包部分源码出现 EILSEQ／缺失；深层导入 computer_use_mcp.runtime 实际抛出 ModuleNotFoundError: computer_use.interaction.read.presentation.interface.geometric.compound.composition，公开 MCP 连续只报告 Execution process exited (None/1)。部署包损坏属于独立环境事故；本修复不修改 SDK 来兼容损坏源码，不恢复或操作虚拟机。


来源 `cua_issues:historical/source-records/cua-dataset/MCP-WORKER-01-lost-startup-runtime-diagnostics.md`。

[同月目录](INDEX.md)
