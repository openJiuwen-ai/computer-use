---
topics: ["target-binding", "input-routing", "window-observation"]
sources: ["cua_issues:issues/CUA-0402/issue.md"]
---

# [macOS] VS Code 首次观察返回的 New File 引用在点击前失效

原问题号 `CUA-0402`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-027。

## 现象与触发条件

打开隔离 VS Code 编辑窗，从首次完整读取选择 New File 控件，点击以创建原笔记。

首个元素 530 报 -25202、stale_target，零派发。稍后同窗口重读得到编号 707，点击打开命名界面并保存笔记。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 6ba167de3b365f193f711e2a1fc85951bcd06ef7cc2194a43481173f987856e3，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

应用或平台约束。阶段为应用控件生存期。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0402/issue.md`。

[同月目录](INDEX.md)
