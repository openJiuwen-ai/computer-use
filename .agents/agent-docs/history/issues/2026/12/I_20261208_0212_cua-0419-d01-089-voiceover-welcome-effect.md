---
topics: ["build-runtime"]
sources: ["cua_issues:issues/CUA-0419/issue.md"]
---

# [macOS] VoiceOver 欢迎窗报效果未知后旁白实际启动

原问题号 `CUA-0419`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D01-089。

## 现象与触发条件

在旁白未运行的原始状态开启旁白，从首次欢迎窗点击一次“使用旁白”。

原生 AX 返回无法完成，公开调用效果未知。等待并确认 VoiceOver 进程状态后，原操作效果已成立。

attempt-005 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 true。 原轮控制记录


## 原记录的归因与证据

应用或平台约束。已确认欢迎窗切换与返回时机有关。当前记录未锁定系统同步等待的具体原因。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0419/issue.md`。

[同月目录](INDEX.md)
