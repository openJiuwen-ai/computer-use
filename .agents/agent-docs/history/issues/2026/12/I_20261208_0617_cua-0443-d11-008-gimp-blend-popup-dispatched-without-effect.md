---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:issues/CUA-0443/issue.md"]
---

# [macOS] GIMP 混合模式菜单定向点击 Overlay 后仍为 Normal

原问题号 `CUA-0443`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D11-008。

## 现象与触发条件

在同一 GIMP 图层组打开混合模式浮窗，对已观察的 Overlay 项定向点击。

点击已派发，浮窗收起但真实模式仍为 Normal。随后同一观察像素的一次显式全局点击选择了 Overlay。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 true。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为GTK 菜单派发后的选择。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0443/issue.md`。

[同月目录](INDEX.md)
