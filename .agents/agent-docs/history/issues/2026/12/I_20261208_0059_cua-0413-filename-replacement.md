---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0413/issue.md"]
---

# [macOS] FreeCAD 已读到原生导出文件名却无法按元素替换

原问题号 `CUA-0413`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-009。

## 现象与触发条件

在 FreeCAD 已打开的另存面板，读取文件名字段并按元素替换成验收文件名。

字段与焦点可读，SDK 返回原生接收上下文未就绪，替换没有派发。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为元素替换准备。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0413/issue.md`。

[同月目录](INDEX.md)
