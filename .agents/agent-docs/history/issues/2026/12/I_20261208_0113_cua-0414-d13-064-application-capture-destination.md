---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0414/issue.md"]
---

# [macOS] Wireshark 重启捕获保留过滤器但写入新文件

原问题号 `CUA-0414`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-064。

## 现象与触发条件

停止含 12 个回环报文的独立捕获后再次开始，检查原草稿是否继续写入。

显示过滤器保持，新文件收到 14 个回环报文，原草稿仍为 12 个。

attempt-002 归档结果未达标，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

应用或平台约束。实测 Wireshark 4.2.14 当前开始捕获流程选择了新的捕获目的文件。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0414/issue.md`。

[同月目录](INDEX.md)
