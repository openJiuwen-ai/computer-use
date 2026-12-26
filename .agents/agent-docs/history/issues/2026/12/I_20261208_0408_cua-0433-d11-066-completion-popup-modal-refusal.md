---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0433/issue.md"]
---

# [macOS] Scribus 路径补全项被所属文件面板的模态拦截

原问题号 `CUA-0433`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D11-066。

## 现象与触发条件

打开 Scribus 文件面板的路径补全列表，从公开观察选中唯一目标补全项并调用 Element.click。

补全项有引用，点击返回 blocked_by_modal 并零派发。留在同一面板用方向键和回车选中对应文件，工程及 PDF 正确生成。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 8e7fd55f7a66d417b9488130a87c56b5412c3eb964b348ab50e7164de584a7f4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为模态与附属弹层范围。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0433/issue.md`。

[同月目录](INDEX.md)
