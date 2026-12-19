---
topics: ["foreground", "window-observation", "documentation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/inactive-menu-acceptance.zh-CN.md", "document-revision:53377d6238dc9260170d5327049e97cda714ff89"]
---

# 后台文档菜单的执行准备

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27 跨应用验收发现，Numbers 与 Pages 的后台窗口会把“导出为”的叶子命令报告为 disabled。应用同时报告该文档是 main/focused window，因此原来的菜单准备认为接收窗口已经正确，直接在 enabled 检查处拒绝。把 AX 窗口状态当作菜单完成更新的证据并不充分。

## 验证及边界

InactiveMenuProbe.swift 使用普通 AppKit 窗口和 NSMenuItemValidation：一个命令只在应用 active 时可用，另一个命令始终禁用。真实 action 回调分别计数，不能以 SDK 不报错代替验收。

修复前：后台读到 disabled；点击被拒绝，实际计数为 0。修复后：同样观察下点击实际计数恰好为 1；始终禁用命令被拒绝，其计数仍为 0。72 次桌面采样覆盖修复验证全程，观察到 4 次前台切换，结束时前台、鼠标、修饰键原始标志与剪贴板计数均恢复；最大采样间隔 56 ms。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/inactive-menu-acceptance.zh-CN.md`。 版本 `53377d6238dc9260170d5327049e97cda714ff89`。 内容摘要 `ae92493b63f524c5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53377d6238dc9260170d5327049e97cda714ff89/docs/archive/acceptance/inactive-menu-acceptance.zh-CN.md)

[同月目录](INDEX.md)
