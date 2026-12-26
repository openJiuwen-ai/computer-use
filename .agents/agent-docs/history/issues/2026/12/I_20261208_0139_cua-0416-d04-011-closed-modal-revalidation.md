---
topics: ["target-binding", "input-routing"]
sources: ["cua_issues:issues/CUA-0416/issue.md"]
---

# [macOS] Calendar 长链中已关闭文件面板的引用阻塞主窗口点击

原问题号 `CUA-0416`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D04-011。

## 现象与触发条件

在本地日历完成涉及文件面板的长链，关闭文件面板后定向点击主窗中的原日历。

回执报旧模态无法重验，原输入为零。单独打开并关闭导出面板的短链可以点击同一位置。

attempt-001 归档结果未达标，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 true。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为模态生命周期校验。 优先级待证。


截至原卡更新日 2026-12-09，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0416/issue.md`。

[同月目录](INDEX.md)
