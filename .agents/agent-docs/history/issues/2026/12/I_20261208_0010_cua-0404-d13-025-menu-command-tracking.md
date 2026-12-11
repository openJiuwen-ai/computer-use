---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0404/issue.md"]
---

# [macOS] GitHub Desktop 原生 New Branch 菜单追踪在指针不在项目上时终止

原问题号 `CUA-0404`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-025。

## 现象与触发条件

读取真实 New Branch 菜单项，保持实际指针在选项外，普通点击该元素。

SDK 进入追踪后收起菜单，命令零派发。任务通过菜单声明的 ⇧⌘N 打开了同一分支对话框。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 6ac171b1db9bc56c80a53e22b802f18e854ca03211763171f5b12125a8d642cd，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为原生菜单选路与恢复。 P3。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0404/issue.md`。

[同月目录](INDEX.md)
