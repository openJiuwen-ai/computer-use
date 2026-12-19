---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261208_0301_cua-0423-unwrap-menu"]
sources: ["cua_issues:issues/CUA-0423/issue.md#L42", "cua_issues:issues/CUA-0423/issue.md#L78"]
---

# [macOS] Blender Smart UV Project 菜单项定向点击未打开设置 · 调查与处置补记

原卡 `CUA-0423` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为弹窗定向鼠标。 优先级待证。

Blender Smart UV Project 的原调用已经送出窗口内 hover 及按放，画面仍未出现设置。键盘选择同一项后出现设置，任务最终通过。

这条记录排除了 SDK 在派发前拒绝。由于未见弹出菜单内部实际收到鼠标事件的位置，无法区分同窗路由、弹窗追踪和坠落在其他区域。

原件 `cua_issues:issues/CUA-0423/issue.md#L42`。

## 固定原应用、菜单与原驱动复验

按原卡更新日编目，段落未给出独立日期。

同版 Blender 4.2.23 使用 D11-073 原工程的隔离副本。用应用自带的菜单命令建立同一个 UV Editing 菜单和已选网格，定向点击实际截图中的 Smart UV Project。用原驱动 e18d68a3 复现：先派发悬停、再本地激活，正确点未打开选项。新驱动将激活准备放到悬停前。三次独立启动各一次原截图点击，均在同一窗口打开 Smart UV 设置，画面读回 Margin Method、Island Margin 和 Unwrap。每轮保持独立见证应用为前台。旧轮只派发一次，原始任务结果仍按历史记录统计。 实际菜单和原驱动对照 · 点击阶段机制

Island Margin 字段另作验收。打开对话框只确认菜单动作完成。 CUA-0424

原件 `cua_issues:issues/CUA-0423/issue.md#L78`。

[原记录 · \[macOS\] Blender Smart UV Project 菜单项定向点击未打开设置](I_20261208_0301_cua-0423-unwrap-menu.md) · [同月目录](INDEX.md)
