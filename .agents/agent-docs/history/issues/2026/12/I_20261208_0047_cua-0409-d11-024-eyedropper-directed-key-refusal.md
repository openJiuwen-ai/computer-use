---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0409/issue.md"]
---

# [macOS] Krita 切回参考窗后定向吸管快捷键未派发

原问题号 `CUA-0409`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D11-024。

## 现象与触发条件

在两个 Krita 工程窗口间切换后，向参考窗定向发送吸管键 p。

SDK 报当前接收上下文未就绪，所请求键未派发。伴随原生窗选择及前台归还准备，后续仍需在参考窗确认工具就绪。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为键盘接收者准备。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0409/issue.md`。

[同月目录](INDEX.md)
