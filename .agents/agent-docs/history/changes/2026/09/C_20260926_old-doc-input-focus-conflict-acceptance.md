---
topics: ["foreground", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/input-focus-conflict-acceptance.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# 全局焦点与控件焦点冲突：修复与验收

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

OSWorld 第 5 题的 Writer 文档中，应用全局 AXFocusedUIElement 仍指首段，首段自身 AXFocused=false，另一个表头段落却报告 AXFocused=true。截图中的光标确实已经移动到表头。

旧版 inputFocus 只要发现全局焦点对象等于请求目标，就直接确认，忽略该对象明确的局部 false。因此模型再次点击首段时收到 verified，但后端没有发起真正的聚焦请求。这与“先前指定表头后报告仍冲突，无法确认输入”的问题是两个不同方向，不能简单统一为放宽校验或一律拒绝。

## 机制与选择

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-26。本次修复防止后端把明确未聚焦的元素误判为已经能够接收输入。原生夹具证明了旧版的真实错投，以及修复后文字进入正确控件；这不表示 LibreOffice 的所有后台焦点问题或 OSWorld 第 5 题已经解决。

## 验证及边界

FocusConflictProbe.swift 使用两个真实 NSTextView，没有代收或转发键盘事件。其应用级 AX getter 可以故意保留旧报告，但原生 setAccessibilityFocused(true) 会真正调用 makeFirstResponder。夹具记录真实 first responder、setter 次数、每个 keyDown 的实际接收者，以及两个编辑器的最终内容。

desktop-focus-conflict.ts 经真实 SDK 调用 focus() 后 typeText("MARK")。它另外启动只读 AX 检查进程，确认系统实际暴露的焦点属性和关系；不会因为 Swift getter 的设计意图就假定 AX 返回符合条件。每轮保存回执、完整观察、截图、原生 oracle、桌面连续采样及清理结果。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/input-focus-conflict-acceptance.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `ac4c1c17b357cd4c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-09/control/input-focus-conflict-acceptance.zh-CN.md)

[同月目录](INDEX.md)
