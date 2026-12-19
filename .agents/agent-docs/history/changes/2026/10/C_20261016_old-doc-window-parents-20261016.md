---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/window-parents-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 原生附属窗口与共享指示按钮的归属

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

2026-10-16，macOS 26.6.1（25G76）、Apple Silicon；源码基线 48314d07。本项补充窗口关系，不按应用名称、窗口标题、大小或位置删除界面，也不修改公共 API、压缩规则和前台策略。

读取后，一些应用会额外出现标题为 Window 的小窗口，随后新建 App 句柄时要求重新选窗。最小 AppKit 程序复现：本项目为系统可见的捕获提示建立 SCStream；系统在目标应用中创建 NSLocalWindowSharingWindow，内容是 WindowSharingSessionButton。它是真实可见界面，不能当成垃圾节点删除。

## 验证及边界

tools/archive/v5/acceptance/v5-native-window-parents.py 使用独立 AppKit 夹具，原生状态文件只用于评分。正式 SDK 执行所有读和按钮点击；测试程序的命令文件只切换夹具的附着／弹窗状态。

普通附属窗口、读取产生共享窗口、再创建 App · 正确保留一个工作根，读到主文档；附属窗口可单独查看，按钮实际回调一次。

原件涉及 原因与原生依据、实现边界、回归与剩余范围。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/window-parents-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `9e05864f4f536c20`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/read/window-parents-20261016.zh-CN.md)

[同月目录](INDEX.md)
