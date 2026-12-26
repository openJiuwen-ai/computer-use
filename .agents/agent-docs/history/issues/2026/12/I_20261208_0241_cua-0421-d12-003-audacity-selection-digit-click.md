---
topics: ["input-routing"]
sources: ["cua_issues:issues/CUA-0421/issue.md"]
---

# [macOS] Audacity 选区秒位元素点击未聚焦

原问题号 `CUA-0421`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-003。

## 现象与触发条件

在自有音频工程定位选区开始时间的秒位，用元素点击进入该位编辑。

原生 AX -25200，回执效果未知，复读焦点仍在音轨。定向坐标在同秒位生效，随后成功输入 3–4 秒区间。

attempt-004 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为元素点击等价性。 P3。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0421/issue.md`。

[同月目录](INDEX.md)
