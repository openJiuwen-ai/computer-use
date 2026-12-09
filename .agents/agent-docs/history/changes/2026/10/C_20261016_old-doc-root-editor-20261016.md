---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/root-editor-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# AX 根编辑器与 Finder 重命名验收

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

同一测试文件夹进入重命名后，独立 Swift 只读探针取得：

编辑器具有独立原生窗口；它不是主文件列表里的文件名展示字段。旧实现先要求 FocusedWindow 匹配，因而在考虑这个精确焦点对象前就返回 unknown。模型改投主文档又会触发主文档准备，可能结束当前行内编辑，不能靠反复按键修复。

## 机制与选择

新增 RootEditorProbe.swift 使用真实 AppKit NSTextView 和独立保护窗口。提供方将编辑器暴露为 AXWindows 根，省略相关窗口属性；没有替换键盘事件分发。外部进程验证这些 AX 属性，应用自身记录实际文本、Return 回调、firstResponder 和保护字段。

旧驱动 SHA-256 0a1082d0bd690c7880da1b5997b9e296e1546c45cdd1c62384fba5146d4740cc 在该结构下拒绝首个替换，文本仍为 before；证据 .artifacts/v5-root-editor-1792111121915445000/。早期夹具初始化、角色和选窗断言失败均保留在 root-editor-before*.log，没有计为产品故障或通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/root-editor-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `d5de7dcda342571c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/control/root-editor-20261016.zh-CN.md)

[同月目录](INDEX.md)
