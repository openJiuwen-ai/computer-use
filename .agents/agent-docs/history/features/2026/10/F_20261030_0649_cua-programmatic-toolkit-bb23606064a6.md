---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:bb23606064a6d8c9e4413c829424f153afeebf54"]
---

# [macOS] 前身 · feat(macos): add opt-in desktop availability diagnostics

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`。

## feat(macos): add opt-in desktop availability diagnostics

2026-10-30T06:49+08:00 · `bb23606064a6d8c9e4413c829424f153afeebf54`

Record only the existing foreground/session facts and pure decision through the request-correlated logger. Use a dedicated disabled-by-default flag; keep absent, strict CFBoolean, invalid and unavailable states distinct without adding desktop queries…

源码或验证入口 `src/backends/macos/Sources/Control/BackgroundTarget.swift`、`src/backends/macos/Sources/Control/NativeDesktopAvailabilityDiagnostics.swift`、`src/backends/macos/Tests/Control/NativeDesktopAvailabilityTests.swift`、`src/backends/macos/Tests/Runtime/test_desktop_availability_projection.py`。

[同月目录](INDEX.md)
