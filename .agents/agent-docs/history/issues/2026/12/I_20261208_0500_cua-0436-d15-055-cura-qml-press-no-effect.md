---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0436/issue.md"]
---

# [macOS] Cura QML Slice 的 AXPress 成功回报没有触发切片

原问题号 `CUA-0436`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-055、D15-066。

## 现象与触发条件

在 Cura 5.6.0 已加载自有模型时调用一次 Slice 元素点击，预期开始切片。

SDK 走 AXPress 并报已派发，界面仍可 Slice。直接系统 AXPress 在 Cura 已为前台时返回 0，切片仍未启动。OpenSCAD 保持前台时同按钮的后台定向坐标一次启动切片。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目执行。同控件的对象动作并不具备本次点击所需的交互语义，SDK 把动作可调用当成业务点击路线合格。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-09，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0436/issue.md`。

[同月目录](INDEX.md)
