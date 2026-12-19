---
topics: ["input-routing", "agent-integration"]
sources: ["cua_issues:issues/CUA-0445/issue.md"]
---

# [macOS] 实时执行错误地用单行 type_text 输入 ParaView 多行脚本

原问题号 `CUA-0445`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D16-051。

## 现象与触发条件

对 ParaView Programmable Filter 脚本编辑区输入一段多行代码。对应操作为可保留换行的 paste。

实时执行先调用 Element.type_text，SDK 返回 invalid_request 且无输入。随后对同一编辑器 paste，脚本被读取并用于有效 VTI。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a58837b212b5a6be38f52d3fd283cedd2d6354e08a473195596242744825e096，全局许可 false。 原轮控制记录


## 原记录的归因与证据

模型工具使用。这是本次 Codex 实时调用的接口语义误用，依据为原调用参数、SDK 合同和后续操作效果。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0445/issue.md`。

[同月目录](INDEX.md)
