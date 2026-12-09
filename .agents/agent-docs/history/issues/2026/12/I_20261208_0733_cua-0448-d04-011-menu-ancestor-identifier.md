---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0448/issue.md"]
---

# [macOS] Calendar 和 Fiji 菜单祖先 AXIdentifier 变化使原叶动作被误拒

原问题号 `CUA-0448`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D04-011、D16-044。

## 现象与触发条件

保持已观察的原菜单叶与菜单原生父子关系，分别在日历导出和 Fiji Properties 上执行一次原调用。

原菜单叶仍可执行，原算法因父菜单项 AXIdentifier 改变在输入前拒绝。日历同原生叶的 AXPress 成功打开导出面板。

attempt-001 归档结果效果待确认，入口 codex_live_sdk，驱动 SHA-256 a58837b212b5a6be38f52d3fd283cedd2d6354e08a473195596242744825e096，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目执行。祖先的可变显示标识被用来代替对真实菜单父子路径的验证。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0448/issue.md`。

[同月目录](INDEX.md)
