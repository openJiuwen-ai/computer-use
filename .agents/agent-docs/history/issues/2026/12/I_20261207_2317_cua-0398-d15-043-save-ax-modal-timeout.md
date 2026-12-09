---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:issues/CUA-0398/issue.md"]
---

# [macOS] OpenSCAD、FreeCAD、QGIS 与 ParaView 打开文件或选项模态后 AX 回报效果未知

原问题号 `CUA-0398`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-009、D15-043、D15-056、D16-051。

## 现象与触发条件

从合法初态对 OpenSCAD 保存按钮、QGIS Select CRS 或 ParaView Save Data 执行一次元素点击。预期打开对应新模态并能继续。

AX 报 -25204 时同次观察已含目标模态。OpenSCAD 原调用 2.257 秒，同初态定向 ⌘S 对照为 0.675 秒。FreeCAD 同现象出现在导出和导入面板，QGIS／ParaView 无重放。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 6ba167de3b365f193f711e2a1fc85951bcd06ef7cc2194a43481173f987856e3，全局许可 false。 原轮控制记录


## 原记录的归因与证据

应用或平台约束。已证实系统返回与界面效果不同步。是否能在不误判其他模态的情况下确认效果，以及哪些系统回调造成时延，仍需机制证据。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0398/issue.md`。

[同月目录](INDEX.md)
