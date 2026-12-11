---
topics: ["target-binding", "performance", "window-observation", "input-routing", "verification"]
sources: ["git:cua-programmatic-toolkit:a571fdf0a0da905e6a8a3c7f984142fb40fe9f76", "git:cua-programmatic-toolkit:2fc579a630667ed0b2ed258183425caaf647dadc", "git:cua-programmatic-toolkit:e3616659128f3fc7810dc853839a2613cdb4f91a", "git:cua-programmatic-toolkit:e6c7a251f304c95315aa250c7e1a2dcfdd2ac267", "git:cua-programmatic-toolkit:c74798db2e1d16b9a6baca408df623fd4714321e", "git:cua-programmatic-toolkit:8eef6933836aced13157f5637e16797d5b656881", "git:cua-programmatic-toolkit:5b63ba0f0384d585f11047dc455775b3844e11b4"]
---

# [macOS] 前身 · Bound desktop key receiver queries to the original operation budget 等 7 项

2026-10-31 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests`、`tests/fixtures`。

## Bound desktop key receiver queries to the original operation budget

2026-10-31T12:22+08:00 · `a571fdf0a0da905e6a8a3c7f984142fb40fe9f76`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Control/NativeDesktopUnit.swift`、`src/backends/macos/Sources/Capture/DesktopKeyboardQueryPurpose.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift` 等。

## Bound desktop key receiver queries to the original operation budget

2026-10-31T12:27+08:00 · `2fc579a630667ed0b2ed258183425caaf647dadc`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Control/NativeDesktopUnit.swift`、`src/backends/macos/Sources/Capture/DesktopKeyboardQueryPurpose.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift` 等。

## Confirm attached dialogs before menu receiver preparation

2026-10-31T14:31+08:00 · `e3616659128f3fc7810dc853839a2613cdb4f91a`

源码或验证入口 `src/backends/macos/Sources/Control/NativeMenuUnit.swift`、`src/backends/macos/Sources/Contracts/NativeInputScope.swift`、`src/backends/macos/Sources/Windowing/NativeMenuContext.swift`、`src/backends/macos/Sources/Windowing/NativeScopeResolver.swift` 等。

## Confirm attached dialogs before menu receiver preparation

2026-10-31T14:39+08:00 · `e6c7a251f304c95315aa250c7e1a2dcfdd2ac267`

源码或验证入口 `src/backends/macos/Sources/Control/NativeMenuUnit.swift`、`src/backends/macos/Sources/Contracts/NativeInputScope.swift`、`src/backends/macos/Sources/Windowing/NativeMenuContext.swift`、`src/backends/macos/Sources/Windowing/NativeScopeResolver.swift` 等。

## Record cached keyboard continuity refusal facts

2026-10-31T20:32+08:00 · `c74798db2e1d16b9a6baca408df623fd4714321e`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeReceiverContinuity.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDiagnostics.swift` 等。

## Record cached keyboard continuity refusal facts

2026-10-31T20:36+08:00 · `8eef6933836aced13157f5637e16797d5b656881`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeReceiverContinuity.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDiagnostics.swift` 等。

## test(macos): reproduce collector binding identity disagreement

2026-10-31T22:33+08:00 · `5b63ba0f0384d585f11047dc455775b3844e11b4`

源码或验证入口 `tests/fixtures/FactBindingReadFault.c`、`tests/fixtures/FactBindingReadFault.md`、`src/backends/macos/Tests/Read/NativeFactBindingCoherenceTests.swift`。

[同月目录](INDEX.md)
