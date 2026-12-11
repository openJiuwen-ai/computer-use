---
topics: ["input-routing"]
sources: ["cua_issues:issues/CUA-0442/issue.md"]
---

# [macOS] QGIS 图层属性 Joins 元素点击未切换页

原问题号 `CUA-0442`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-061。

## 现象与触发条件

在原 QGIS 图层属性页打开 Symbology 后点左栏 Joins，预期同一面板切到连接页。

SDK 走 AXPress 并报告已派发，图像仍为 Symbology。对同一项一次定向坐标点击，页面实际切到 Joins。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为元素点击等价性。 P3。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0442/issue.md`。

[同月目录](INDEX.md)
