---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0440/issue.md"]
---

# [macOS] QGIS 同一 Qt 树行的 AX 代理变化导致右键误拒

原问题号 `CUA-0440`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-056、D15-061。

## 现象与触发条件

在后台 QGIS 对已观察的 planning_points 或 BOM 图层行，调用一次元素右键打开其菜单。

原版命中代理与树里持有的代理不同，当成其他控件零派发。实际原图层仍在，窗口定向坐标一度用于恢复。

attempt-005 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目执行。Qt 树枚举与点命中会重建 AX 引用，真实对象仍由共同父容器和明确行归属证实。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0440/issue.md`。

[同月目录](INDEX.md)
