---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:48217d69f58c6641d8bcb1e47c58ee01200bb18c", "git:cua-programmatic-toolkit:ed6100364db1f645a59ea067d46a33e08f7b6710", "git:cua-programmatic-toolkit:5937f9e241d6ac164a70b2885974ed8e91971821", "git:cua-programmatic-toolkit:8668847cd25dfa2e7a7eb5aa7b321982f3ea85d6", "git:cua-programmatic-toolkit:99b5ae94f980560ff416ab1c7ae2031ad2c5a8c1"]
---

# [macOS] 前身 · fix(macos): use session facts for desktop availability 等 5 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/research`、`src/interaction`、`tests`、`tests/sdk`。

## fix(macos): use session facts for desktop availability

2026-10-30T06:17+08:00 · `48217d69f58c6641d8bcb1e47c58ee01200bb18c`

Share a pure decision at target validation and event-source allocation. Accept active loginwindow system UI only with typed public session facts and a false or absent private lock report; preserve explicit session refusals, ordinary app unknown admis…

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/BackgroundTarget.swift`、`src/backends/macos/Sources/Control/NativeDesktopAvailability.swift`、`src/backends/macos/Sources/Control/NativeDesktopAvailabilityPolicy.swift` 等。

## fix(macos): prepare addressed cells with exact table selection

2026-10-30T21:27+08:00 · `ed6100364db1f645a59ea067d46a33e08f7b6710`

源码或验证入口 `src/interaction/write/resolution/receiver.py`、`src/interaction/write/resolution/passes/resolve_text.py`、`src/backends/macos/Sources/Contracts/NativeInputUnit.swift`、`src/backends/macos/Sources/Runtime/NativeExecutionReceipt.swift` 等。

## fix(macos): prepare addressed cells with exact table selection

2026-10-30T21:44+08:00 · `5937f9e241d6ac164a70b2885974ed8e91971821`

源码或验证入口 `src/interaction/write/resolution/receiver.py`、`src/interaction/write/resolution/passes/resolve_text.py`、`src/backends/macos/Sources/Contracts/NativeInputUnit.swift`、`src/backends/macos/Sources/Runtime/NativeExecutionReceipt.swift` 等。

## fix(macos): recover proved lost replacement ranges before content

2026-10-30T23:46+08:00 · `8668847cd25dfa2e7a7eb5aa7b321982f3ea85d6`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/NativeReplacementUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementAccess.swift`、`src/backends/macos/Sources/Control/NativePreparedInputAccess.swift` 等。

## fix(macos): recover proved lost replacement ranges before content

2026-10-30T23:51+08:00 · `99b5ae94f980560ff416ab1c7ae2031ad2c5a8c1`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/NativeReplacementUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementAccess.swift`、`src/backends/macos/Sources/Control/NativePreparedInputAccess.swift` 等。

[同月目录](INDEX.md)
