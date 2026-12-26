---
topics: ["action-receipts", "input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/cua-click-dispatch-2026-10-22.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# [macOS] cua-driver macOS 点击派发路线

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

当前后台左键的完整实现不只是给 CGEvent 补一个 PID：它包含按点尝试 AX、精确窗口准入、目标焦点记录、特殊鼠标事件序列、私有投递，以及前台／key focus 的维护。

已确认的一项差异是：cua-driver 的后台左键配方给 CGEventSetWindowLocation 写屏幕坐标，本项目给该字段写窗口局部坐标。 但补充阅读 Codex 新版制品复核 后，需要收窄这项判断：Codex 已核验的构造器也计算局部坐标，其投递包装器也指向 CGEventPostToPid 导出名。不能仅凭与 CUA 不同，就认定本项目的局部坐标或公开 PID 通道错误。应结合事件构造、焦点准备和目标内部接收状态验证；第 5 节补充三方对照。上游的函数名和部分旧注释仍称其为 window-local，不能只看命名判断。

## 验证及边界

先做不依赖应用名的最小 AppKit／Qt 场景，记录应用内部活跃状态、实际 key window、控件收到的局部坐标、down/up 与按钮回调次数，同时观察用户前台与窗口次序。外部 PID 事件监听不能替代目标内部这些证据。

固定准备、序列和通道，验证当前构造方式下局部／屏幕位置字段的差异；再独立比较 NSEvent／CGEvent 构造。覆盖非零原点、负坐标显示器、缩放与 y 翻转，避免把构造和坐标同时改变后归因到一个因素。

原件涉及 主要结论、1. 入口与分支、元素点击、窗口坐标点击、2. 后台左键：准备、序列、传输、准备使用原始 focus record。

原件 `cua-programmatic-toolkit:docs/research/control/cua-click-dispatch-2026-10-22.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `e26751ffab0f1a05`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/research/control/cua-click-dispatch-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
