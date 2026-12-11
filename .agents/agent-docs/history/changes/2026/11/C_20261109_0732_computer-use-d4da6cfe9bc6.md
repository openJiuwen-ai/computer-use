---
topics: ["foreground"]
sources: ["git:computer-use:d4da6cfe9bc654293ef4a6ccfdef0eb0820f84cf"]
---

# SDK · Reuse an unchanged direct element focus attempt within one replacement

2026-11-09 的本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `os_adapter/macos`、`tests/native`。

## Reuse an unchanged direct element focus attempt within one replacement

2026-11-09T07:32+08:00 · `d4da6cfe9bc654293ef4a6ccfdef0eb0820f84cf`

Editor and keyboard candidates can independently fail readiness after the same acknowledged AXFocused setter. Reuse only its settled negative preparation in the exact same live context, while retaining each route’s fresh readiness and all actual prep…
Cover four equivalent attempts, delayed readiness, changed or missing evidence, activation invalidation, and failed or interrupted preparation with native regressions.

源码或验证入口 `os_adapter/macos/Sources/Runtime/NativeOperation.swift`、`os_adapter/macos/Sources/Control/NativeKeyboardUnit.swift`、`os_adapter/macos/Sources/Control/NativeSelectedTextUnit.swift`、`os_adapter/macos/Sources/Control/Routes/NativeRouteModel.swift` 等。

[同月目录](INDEX.md)
