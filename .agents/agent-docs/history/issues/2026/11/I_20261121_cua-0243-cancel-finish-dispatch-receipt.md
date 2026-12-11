---
topics: ["input-routing", "agent-integration", "build-runtime"]
sources: ["cua_issues:issues/CUA-0243/issue.md"]
---

# [macOS] 取消独立 finish 时 SDK/MCP 遗失已知输入派发

原问题号 `CUA-0243`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

MCP 只有取消错误而没有已派发回执，SDK 原回执缺失。


## 原记录的归因与证据

异常提前退出绕过已完成步骤的统一回执发布。


## 证据范围

原生回复为内存注入，未把离线故障算为实机。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0243/issue.md`。

[同月目录](INDEX.md)
