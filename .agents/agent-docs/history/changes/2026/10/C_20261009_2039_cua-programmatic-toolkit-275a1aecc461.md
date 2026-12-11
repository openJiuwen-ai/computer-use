---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:275a1aecc461ea726379118b4f35775b9bb12801"]
---

# 前身 · [control] Resolve transient native field editors for reliable PDF input

2026-10-09 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/archive`、`tests/desktop`、`tests/fixtures`、`docs/design`。

## [control] Resolve transient native field editors for reliable PDF input

2026-10-09T20:39+08:00 · `275a1aecc461ea726379118b4f35775b9bb12801`

Bind input context to semantic controls and resolve live editors through native parent relationships. Prepare text-field clicks as input positioning and wait for newly exposed editor state without replaying input.

源码或验证入口 `src/backends/macos/Sources/Control/ElementText.swift`、`src/backends/macos/Sources/Control/ElementKeyboard.swift`、`src/backends/macos/Sources/Shared/ElementInspection.swift`、`src/backends/macos/Sources/Shared/ControlCapabilities.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/275a1aecc461ea726379118b4f35775b9bb12801)

[同月目录](INDEX.md)
