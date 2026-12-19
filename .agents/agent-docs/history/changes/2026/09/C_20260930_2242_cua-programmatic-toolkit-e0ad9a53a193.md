---
topics: ["foreground"]
sources: ["git:cua-programmatic-toolkit:e0ad9a53a193e7b8a993db0b85cf411a16289150"]
---

# 前身 · [control] Prefer background input and remove automatic foreground restoration

2026-09-30 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/desktop`、`docs/research`、`tools`、`docs/archive`。

## [control] Prefer background input and remove automatic foreground restoration

2026-09-30T22:42+08:00 · `e0ad9a53a193e7b8a993db0b85cf411a16289150`

Use authorized foreground assistance only when background preparation fails before requested input is dispatched. Preserve input cleanup without switching back to the previous app, and cover transient editors, menus, cancellation and application acti…

源码或验证入口 `src/observation/action-presentation.ts`、`src/backends/macos/Sources/Runtime/main.swift`、`src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Runtime/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e0ad9a53a193e7b8a993db0b85cf411a16289150)

[同月目录](INDEX.md)
