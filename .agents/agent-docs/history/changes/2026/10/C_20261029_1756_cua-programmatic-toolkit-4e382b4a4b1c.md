---
topics: ["window-observation", "verification", "performance"]
sources: ["git:cua-programmatic-toolkit:4e382b4a4b1c4afe934bc8c71719a96ebd4c57da", "git:cua-programmatic-toolkit:d25d86126a680ab628523c8a6bb7f346571177bb", "git:cua-programmatic-toolkit:a1fb3a6c0f212fcd6f1cc094832db64223f6231f", "git:cua-programmatic-toolkit:9d530c025294911237f2ef2566d1180440d0ba68", "git:cua-programmatic-toolkit:ea3e9482c4f4440d913583af55abbdc60d2e2227"]
---

# [macOS] 前身 · [control] Preserve macOS input and observation improvements 等 5 项

2026-10-29 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests/sdk`、`src/protocol`、`integrations`。

## [control] Preserve macOS input and observation improvements

2026-10-29T17:56+08:00 · `4e382b4a4b1c4afe934bc8c71719a96ebd4c57da`

源码或验证入口 `src/client/images.py`、`src/client/computer.py`、`src/native/semantics.py`、`src/native/transport.py` 等。

## [control] Bind popup AXPress to its observed logical owner

2026-10-29T21:49+08:00 · `d25d86126a680ab628523c8a6bb7f346571177bb`

源码或验证入口 `src/backends/macos/Sources/Read/NativeFactCollector.swift`、`src/backends/macos/Sources/Control/NativeUnitBoundary.swift`、`src/backends/macos/Sources/Contracts/NativeScopeAccess.swift`、`src/backends/macos/Sources/Objects/ApplicationElements.swift` 等。

## [tests] Add a staged non-key coordinate window probe

2026-10-29T22:13+08:00 · `a1fb3a6c0f212fcd6f1cc094832db64223f6231f`

源码或验证入口 `tests/fixtures/NonKeyCoordinateProbe.swift`、`src/backends/macos/Tests/Acceptance/NonKeyCoordinateAcceptance.py`、`tests/integration/sdk/test_nonkey_coordinate_acceptance_harness.py`。

## diagnostics: attribute existing native window queries by root and getter

2026-10-29T22:37+08:00 · `9d530c025294911237f2ef2566d1180440d0ba68`

源码或验证入口 `src/backends/macos/Sources/Windowing/WindowGeometry.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryTiming.swift`、`tests/run_macos.py` 等。

## macos: diagnose cached desktop capture census changes

2026-10-29T23:51+08:00 · `ea3e9482c4f4440d913583af55abbdc60d2e2227`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Capture/DesktopCaptureDiagnostics.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Capture/DesktopCaptureDiagnosticsTests.swift` 等。

[同月目录](INDEX.md)
