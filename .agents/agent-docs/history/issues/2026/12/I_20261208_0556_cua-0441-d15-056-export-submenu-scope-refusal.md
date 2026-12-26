---
topics: ["window-observation", "agent-integration"]
sources: ["cua_issues:issues/CUA-0441/issue.md"]
---

# [macOS] QGIS 已观察 Export 子菜单项被范围校验拒绝

原问题号 `CUA-0441`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-056。

## 现象与触发条件

在 planning_points 的原图层上下文菜单刚出现时，对已观察的 Export 项 openMenu。

SDK 以元素超出 App 或窗口范围拒绝，回执 effect none。后来通过同图层的应用 Layer 菜单 Save As 打开表单，并导出正确 GeoPackage。

attempt-005 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为目标范围验证。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0441/issue.md`。

[同月目录](INDEX.md)
