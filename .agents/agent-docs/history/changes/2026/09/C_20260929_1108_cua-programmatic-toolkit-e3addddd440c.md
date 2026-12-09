---
topics: ["target-binding"]
sources: ["git:cua-programmatic-toolkit:e3addddd440cd83b0f8d3c4da5d5b6b3a24701a7"]
---

# 前身 · [control] Insert native text through the actual selection and bound receiver

2026-09-29 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/desktop`、`tests/fixtures`。

## [control] Insert native text through the actual selection and bound receiver

2026-09-29T11:08+08:00 · `e3addddd440cd83b0f8d3c4da5d5b6b3a24701a7`

Use bounded native/web ancestry classification based on Peekaboo’s route design and CUA’s whole AXSelectedText edit pattern. Keep search, web and document controls on existing routes.
Validation: 100 shared native chains; 60 exclusive window/close/undo chains; 20 explicit-read continuation chains; 34 element-input checks; dynamic editor handoff, WebKit with authorized assist and a ReAct native task.

源码或验证入口 `src/backends/macos/Sources/Control/ElementText.swift`、`src/backends/macos/Sources/Control/AppInputCommands.swift`、`src/backends/macos/Sources/Shared/ApplicationAccess.swift`、`src/backends/macos/Sources/Control/NativeTextReplacement.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e3addddd440cd83b0f8d3c4da5d5b6b3a24701a7)

[同月目录](INDEX.md)
