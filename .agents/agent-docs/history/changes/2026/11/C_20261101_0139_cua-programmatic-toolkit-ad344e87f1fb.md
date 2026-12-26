---
topics: ["target-binding", "input-routing", "build-runtime", "performance"]
sources: ["git:cua-programmatic-toolkit:ad344e87f1fb8cf4a45016ea9c676aac2d8e3413", "git:cua-programmatic-toolkit:c8ae22306a9df5ff3547855803c234bfb332ffb8", "git:cua-programmatic-toolkit:e7e652fbc5c5f69e8fd3e9c7f8fa9b9334824003", "git:cua-programmatic-toolkit:ca6646b7c1f4a4a55ffe9268b97068bf38ec26f9", "git:cua-programmatic-toolkit:f76ae42f04d97a13e8e3cfcb7b11cabd99834513", "git:cua-programmatic-toolkit:9f93ed256d97a48879f5873f15632b51711f84c8", "git:cua-programmatic-toolkit:7c478061410502fe87399e629e0823bb7928b91b"]
---

# 前身 · Diagnose keyboard continuity refusals after paired cleanup 等 7 项

2026-11-01 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests`。

## Diagnose keyboard continuity refusals after paired cleanup

2026-11-01T01:39+08:00 · `ad344e87f1fb8cf4a45016ea9c676aac2d8e3413`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/PairedInput.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDelivery.swift` 等。

## Diagnose keyboard continuity refusals after paired cleanup

2026-11-01T02:15+08:00 · `c8ae22306a9df5ff3547855803c234bfb332ffb8`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/PairedInput.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDelivery.swift` 等。

## Validate cell preparation against retained input resources

2026-11-01T02:42+08:00 · `e7e652fbc5c5f69e8fd3e9c7f8fa9b9334824003`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardResources.swift`、`src/backends/macos/Sources/Control/Routes/Passes/BuildNativeKeyboardRoute.swift`、`src/backends/macos/Tests/Control/NativeKeyboardResourcesTests.swift` 等。

## Diagnose keyboard continuity refusals after paired cleanup

2026-11-01T03:02+08:00 · `ca6646b7c1f4a4a55ffe9268b97068bf38ec26f9`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/PairedInput.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDelivery.swift` 等。

## Validate cell preparation against retained input resources

2026-11-01T03:02+08:00 · `f76ae42f04d97a13e8e3cfcb7b11cabd99834513`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardResources.swift`、`src/backends/macos/Sources/Control/Routes/Passes/BuildNativeKeyboardRoute.swift`、`src/backends/macos/Tests/Control/NativeKeyboardResourcesTests.swift` 等。

## Distinguish earlier release refusal from an existing continuity error

2026-11-01T10:02+08:00 · `9f93ed256d97a48879f5873f15632b51711f84c8`

源码或验证入口 `src/backends/macos/Tests/Control/NativeKeyboardRefusalDetailsTests.swift`。

## Expose cached keyboard readiness refusal witnesses

2026-11-01T13:47+08:00 · `7c478061410502fe87399e629e0823bb7928b91b`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardDiagnostics.swift`、`src/backends/macos/Tests/Runtime/test_source_architecture.py`、`src/backends/macos/Tests/Control/NativeKeyboardDiagnosticsTests.swift`。

[同月目录](INDEX.md)
