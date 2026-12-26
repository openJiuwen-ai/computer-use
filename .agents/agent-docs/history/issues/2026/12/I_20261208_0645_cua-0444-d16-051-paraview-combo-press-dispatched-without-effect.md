---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0444/issue.md"]
---

# [macOS] ParaView 组合框弹出项 AXPress 后未选择 vtkImageData

原问题号 `CUA-0444`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D16-051。

## 现象与触发条件

在 ParaView 5.13.3 的输出类型列表已展开时用元素点击选择 vtkImageData。

点击走 AXPress 并报告已派发，实际值仍为 Same as Input。原列表内定向方向键加回车准确选择所需值。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a58837b212b5a6be38f52d3fd283cedd2d6354e08a473195596242744825e096，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目执行。原元素点击选用的动作没完成这次组合框选择。仍需原生对照确定 Qt 路径中动作的真实处理与适用边界。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0444/issue.md`。

[同月目录](INDEX.md)
