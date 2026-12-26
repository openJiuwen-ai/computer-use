---
topics: ["agent-integration"]
sources: ["cua_issues:issues/CUA-0397/issue.md"]
---

# [macOS] 参考 Agent 模型服务 HTTP 402，未进入电脑操作

原问题号 `CUA-0397`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D03-059。

## 现象与触发条件

用已配置参考 Agent 跑隔离 PDF 高亮任务，记录模型服务与实际工具调用。

模型服务 HTTP 402，进程退出，电脑操作调用为零。该题同批另外的公开 SDK 实跑取得通过。

attempt-002 归档结果运行器错误，入口 reference_agent_mcp，驱动 SHA-256 6ba167de3b365f193f711e2a1fc85951bcd06ef7cc2194a43481173f987856e3，全局许可 false。 原轮控制记录


## 原记录的归因与证据

执行环境。阻塞发生在参考 Agent 的模型服务阶段。原记录未进一步确认账号计费或服务路径的具体根因。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0397/issue.md`。

[同月目录](INDEX.md)
