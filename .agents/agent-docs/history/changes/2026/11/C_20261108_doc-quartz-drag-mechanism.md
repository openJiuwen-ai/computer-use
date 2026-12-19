---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/preview-drag-ab/quartz-drag-mechanism.zh-CN.md"]
---

# R200-P018 定向拖拽的可区分机制

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D03-052 的两次应用定向拖拽把完整事件投递给正确 Preview 实例，却没有重排。随后对照已排除该实例处于后台这个必要解释。前台定向仍只选择 P3。第一份记录中，全局路线同样使用 (131,670) → (131,159) 屏幕端点并实际重排。SDK 的回执确认投递和清理，AppKit 拖放会话是否开始、持续及成功落下仍需接收端证据。 问题记录

App 定向和 Computer 全局共用 NativePointerEvents，也使用同一个 Input.source()，创建的是私有事件状态源。两条拖拽序列都有 move、down、起点处零位移 dragged、逐步移动以及成对 up。定向路线额外发送 mouseEntered。生成时共享 down/up 的 mouseEventNumber，并给移动事件设置累计量化后的整数位移。现有真实日志中的 directed 和 HID 都有 61 个 dragged 事件。 事件构造 · 事件源

原件 `cua-docs:evidence/replay-200-20261108/preview-drag-ab/quartz-drag-mechanism.zh-CN.md`。 内容摘要 `8a06aa40bf61f722`。

[同月目录](INDEX.md)
