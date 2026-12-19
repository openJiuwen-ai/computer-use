---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0428/issue.md"]
---

# [macOS] Kdenlive 项目设置 AXPress 依赖窗口置前

原问题号 `CUA-0428`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-026。

## 现象与触发条件

在已打开的隔离工程中保持其他应用在前台，对原 Project Settings 菜单项执行普通点击和显式 AXPress。

两个后台调用均在准备阶段零派发。一次显式 Computer.click 将原窗置前后，同一菜单项的 AXPress 打开设置。

attempt-005 归档结果初态未成立，入口 codex_live_sdk，驱动 SHA-256 8e7fd55f7a66d417b9488130a87c56b5412c3eb964b348ab50e7164de584a7f4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为后台菜单接收者准备。 P4。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0428/issue.md`。

[同月目录](INDEX.md)
