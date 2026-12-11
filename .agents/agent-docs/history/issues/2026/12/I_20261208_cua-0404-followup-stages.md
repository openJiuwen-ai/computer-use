---
topics: ["window-observation"]
relations:
  follows: ["I_20261208_0010_cua-0404-d13-025-menu-command-tracking"]
sources: ["cua_issues:issues/CUA-0404/issue.md#L42"]
---

# [macOS] GitHub Desktop 原生 New Branch 菜单追踪在指针不在项目上时终止 · 调查与处置补记

原卡 `CUA-0404` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为原生菜单选路与恢复。 P3。

原普通点击实际选中了必须跟踪物理指针的窗口定向菜单路线。指针位于项外时 SDK 正确停止这条路线，但原调用至此结束。菜单已声明的同窗命令 ⇧⌘N 在确认原分支未创建后立即打开相同的 New Branch 对话框。

原回执的 route 是 macos.menuCommand.windowDirected.v1。源码的 requireTrackingPointer 只证明跟踪路线已有冲突，原菜单命令的公开等价输入已在该次任务验证。

原件 `cua_issues:issues/CUA-0404/issue.md#L42`。

[原记录 · \[macOS\] GitHub Desktop 原生 New Branch 菜单追踪在指针不在项目上时终止](I_20261208_0010_cua-0404-d13-025-menu-command-tracking.md) · [同月目录](INDEX.md)
