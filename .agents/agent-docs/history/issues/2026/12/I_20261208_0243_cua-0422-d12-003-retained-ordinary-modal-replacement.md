---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0422/issue.md"]
---

# [macOS] Audacity 旧普通模态关闭后仍阻塞新导出窗口

原问题号 `CUA-0422`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-003。

## 现象与触发条件

关闭 Audacity 的导出方式普通模态，打开新导出面板并定向点击新文件名字段。

旧 AX 引用失效，WindowServer 仍留一个离屏无父对象；旧逻辑认为先前模态不可重验，新窗口点击零派发。

attempt-004 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目执行。失效 AX、原生脱离与离屏的组合关闭证据先前只适用于 sheet，没有覆盖普通模态。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0422/issue.md`。

[同月目录](INDEX.md)
