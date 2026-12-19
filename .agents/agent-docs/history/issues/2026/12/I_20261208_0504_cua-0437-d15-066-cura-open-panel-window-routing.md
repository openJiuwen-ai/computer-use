---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0437/issue.md"]
---

# [macOS] Cura 显式窗口范围拒绝路径快捷键，刷新后 App 范围可用

原问题号 `CUA-0437`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-066。

## 现象与触发条件

打开 Cura 文件面板，对已列出的 Window 5 发送定向 ⌘⇧G。

显式窗口范围调用零派发。重新读取并使用应用范围的同一快捷键后，原文件面板的路径子层打开。

attempt-002 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 true。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为显式窗口与默认范围选路。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0437/issue.md`。

[同月目录](INDEX.md)
