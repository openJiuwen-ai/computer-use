---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/nonstandard-window-acceptance.zh-CN.md", "document-revision:fea3ab5909bb14c6515a75b86df11362a30d991d"]
---

# 非标准 AX 顶层界面验收

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

2026-09-27，Finder 重命名编辑器揭露一个通用假设错误：AXWindows 可以直接列出 AXTextField，其 AX 几何描述内容区，WindowServer 几何描述整个浮层。原来只接受 AXWindow／AXSheet，导致编辑器虽然可见，却在输入窗口边界校验时被当成未知弹窗。

窗口目录和原生归属解析同时接受应用明确列在 AXWindows 中的对象，保留真实角色，不伪装成按钮或普通窗口。

## 机制与选择

NonstandardWindowProbe.swift 用 AppKit 窗口暴露非窗口角色和缩小的 AX 内容边界，内部使用正常 NSTextField。旧版对目标输入拒绝，错误是 application input window changed，实际内容未变；证据 .artifacts/nonstandard-window-1790495736783/。

修复后通过 SDK 对指定字段替换中文和 emoji，再按 Return，实际值为 GA 中文🙂、提交回调恰好一次、无关字段仍为 unchanged。87 次桌面采样、最大间隔 59 ms，结束时前台、鼠标、修饰键和剪贴板计数恢复；证据 .artifacts/nonstandard-window-1790495872666/。夹具关闭 NSCell.sendsActionOnEndEditing，以免焦点离开也调用同一个业务回调，明确区分提交和失焦。

原件 `cua-programmatic-toolkit:docs/nonstandard-window-acceptance.zh-CN.md`。 版本 `fea3ab5909bb14c6515a75b86df11362a30d991d`。 内容摘要 `381184e0b3f92dbc`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/fea3ab5909bb14c6515a75b86df11362a30d991d/docs/nonstandard-window-acceptance.zh-CN.md)

[同月目录](INDEX.md)
