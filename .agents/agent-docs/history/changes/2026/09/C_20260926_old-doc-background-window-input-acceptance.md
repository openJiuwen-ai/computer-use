---
topics: ["input-routing", "foreground", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/background-window-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 后台窗口输入：独立对照与限制

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

输入时序修复后的第 10 题再次在正文输入之前复现相同的后台窗口准备限制。当前 ScreenCapture.inputWindow 允许 AXMainWindow 回退；它确认的是候选窗口范围，不是跨进程读取到的 AppKit keyWindow。清缓存、重复同一个激活通知、放宽为只看局部 AXFocused=true，都没有补充建立响应链的新机制，不作为修复合入。

复核 Apple AX／AppKit 公开入口及已缓存的 Hammerspoon、Peekaboo、Cua、yabai 实现后，没有找到满足本项目 shared 约束的新通用路线。makeKey()、makeFirstResponder() 是拥有窗口的应用内对象操作；现有外部开源路线还依赖应用前台激活、用户前台失焦或模拟鼠标，不能直接视为不干扰用户的后台方案。这是本次有证据场景的兼容性边界，不代表所有 macOS 后台输入都不可用，也不应把缺少全局焦点一概当成拒绝理由。

原件涉及 第 9 题的实际状态、不依赖 LibreOffice 的复现、为什么不能把主窗口当作输入保证、2026-09-26 有界复核结论。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/background-window-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `596684a6ad560b80`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/background-window-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
