---
topics: ["build-runtime"]
sources: ["git:cua-programmatic-toolkit:a08862186d2a6bd75ce957b6253e8d6626a38908"]
---

# 前身 · [control] Drain paired input releases before graceful shutdown

2026-09-29 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/desktop`、`src/scripts`。

## [control] Drain paired input releases before graceful shutdown

2026-09-29T10:40+08:00 · `a08862186d2a6bd75ce957b6253e8d6626a38908`

Pin pointer and keyboard delivery to the prepared route and original process generation. Share idempotent release and the existing 30 ms post-release interval across normal and cancelled paths; graceful shutdown now waits for that cleanup.
Validation: indexed Swift sources compile independently; paired-input fault tests pass; 100 seeded exclusive drag interruptions cover cancel, EOF, SIGTERM/INT/HUP, deadline and SDK close.

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Control/PairedInput.swift`、`src/backends/macos/Sources/Control/PointerInput.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a08862186d2a6bd75ce957b6253e8d6626a38908)

[同月目录](INDEX.md)
