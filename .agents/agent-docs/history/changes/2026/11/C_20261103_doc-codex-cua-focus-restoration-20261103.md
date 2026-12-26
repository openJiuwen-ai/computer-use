---
topics: ["foreground"]
sources: ["cua-docs:codex-cua-focus-restoration-20261103.zh-CN.md"]
---

# Codex CUA 前台恢复与焦点保护：本机实现核对

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

本机版本确实有“记录原前台应用 → 准备目标应用 → 必要时重新激活原应用”的实现。已经确认真实的 activateWithOptions: 调用及其接收者，不只是根据函数名推测。

但准确的范围是：恢复分支位于 SyntheticAppFocusEnforcer.safelyEnforceActiveState(for:) 内，即合成激活的准备机制中；不能概括为“所有工具调用结束时，无条件恢复全部窗口状态”。目标应用在进入该函数时已经是真实前台，会走另一条分支，不进行这里所说的“恢复之前的其他应用”。

## 机制与选择

真实前台与应用内部焦点不是同一状态。 SyntheticAppFocusEnforcer 分开管理 applicationBelievesItHasFocus、applicationBelievesItIsActive 和 applicationIsActive，并向目标 PID 发送合成事件。内部控件可保持 focused，而系统真实前台是另一个应用。

合成焦点清理不等于恢复原前台。 deactivateFocusEnforcer 的相关路径向目标发送合成的失活事件；上节找到的重新激活原应用发生在另一个位置。

## 验证及边界

本日通过 CUA 点击重复类型：普通元素点击未展开；显式改用箭头坐标点击后展开。后者的系统通知记录腾讯会议于 11:11:45.600875 成为前台、Codex 于 11:11:45.683304 恢复前台，均发生在坐标调用返回前。用户确认菜单仍展开。这补上了上述报告当时缺少的单次调用前台往返证据，但仍不能推出所有操作都会恢复所有窗口状态。

本次还发现 CUA 的 AX 路线没有菜单出现确认，部分 AX 错误会被包装层忽略；后续窗口截图漏掉了实际仍展开的弹层。完整选路分析、证据边界及对本项目的意义见 重复类型点击调查。

原件 `cua-docs:codex-cua-focus-restoration-20261103.zh-CN.md`。 内容摘要 `2e3847351c2efb57`。

[同月目录](INDEX.md)
