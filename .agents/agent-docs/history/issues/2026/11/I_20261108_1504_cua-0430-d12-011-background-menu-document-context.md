---
topics: ["target-binding", "window-observation", "documentation"]
sources: ["cua_issues:issues/CUA-0430/issue.md"]
---

# [macOS] REAPER 已确认菜单接收者仍被文档枚举上限拒绝

原问题号 `CUA-0430`。按来源明确的发现时间编入 2026-11-08。

发现批次 `replay-200-20261108`。

关联任务 D12-011。

## 现象与触发条件

在 REAPER 原文档窗后方运行，读取同一后台菜单，保留确切菜单接收窗口并点击设置或操作。

旧版已有接收者仍重复解析文档，126 个直接 AX 子项超出 64 项上限后零派发。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 8e7fd55f7a66d417b9488130a87c56b5412c3eb964b348ab50e7164de584a7f4，全局许可 true。 原轮控制记录


## 原记录的归因与证据

项目执行。文档上下文准备只需要用于尚未确认的接收者，旧机制把它用于所有后台菜单操作。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0430/issue.md`。

[同月目录](INDEX.md)
