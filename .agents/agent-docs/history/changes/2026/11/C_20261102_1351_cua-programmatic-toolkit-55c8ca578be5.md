---
topics: ["input-routing", "window-observation"]
sources: ["git:cua-programmatic-toolkit:55c8ca578be5166f15749c199d0d9e273917903f", "git:cua-programmatic-toolkit:706bc24e8432cfdfd59a02cf5f4b7e23ec5fa0dc", "git:cua-programmatic-toolkit:7f59a2ac3fd03fd0c3168f3d42e08dbea7f41449", "git:cua-programmatic-toolkit:920e6dd94eec3b2611b31c764e6779f9673fa9eb", "git:cua-programmatic-toolkit:5053d5571cae75b502f075644f13eb0c76223266", "git:cua-programmatic-toolkit:0b8a34de98fe9c0a988cd4304d8a70c663d27fa8", "git:cua-programmatic-toolkit:19408cccff39f074cb849ae0649dcf3e662da17b"]
---

# 前身 · Qualify keyboard insertion when text views omit AXEnabled 等 7 项

2026-11-02 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/sdk`、`src/interaction`、`tests/fixtures`。

## Qualify keyboard insertion when text views omit AXEnabled

2026-11-02T13:51+08:00 · `55c8ca578be5166f15749c199d0d9e273917903f`

源码或验证入口 `src/interaction/write/routes/policy.py`、`src/backends/macos/Sources/Control/NativeKeyboardInsertionEligibility.swift`、`tests/fixtures/KeyboardInsertionReadFault.c`、`tests/sdk/native/test_keyboard_insertion_native_producer.py` 等。

## Prepare inactive applications before directed clicks

2026-11-02T15:07+08:00 · `706bc24e8432cfdfd59a02cf5f4b7e23ec5fa0dc`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/Click/NativeClickPreparationPipeline.swift`、`src/backends/macos/Sources/Control/Click/Passes/SampleNativeClickPreparation.swift`、`src/backends/macos/Sources/Control/Click/Passes/ConfirmNativeClickApplication.swift` 等。

## Prepare inactive applications before directed clicks

2026-11-02T15:07+08:00 · `7f59a2ac3fd03fd0c3168f3d42e08dbea7f41449`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/Click/NativeClickPreparationPipeline.swift`、`src/backends/macos/Sources/Control/Click/Passes/SampleNativeClickPreparation.swift`、`src/backends/macos/Sources/Control/Click/Passes/ConfirmNativeClickApplication.swift` 等。

## Prepare inactive applications before directed clicks

2026-11-02T15:21+08:00 · `920e6dd94eec3b2611b31c764e6779f9673fa9eb`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/Click/NativeClickPreparationPipeline.swift`、`src/backends/macos/Sources/Control/Click/Passes/SampleNativeClickPreparation.swift`、`src/backends/macos/Sources/Control/Click/Passes/ConfirmNativeClickApplication.swift` 等。

## Route proved native service clicks through their original endpoint

2026-11-02T15:29+08:00 · `5053d5571cae75b502f075644f13eb0c76223266`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerUnit.swift`、`src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/NativeElementHitSystem.swift`、`src/backends/macos/Sources/Control/NativePointerRecipient.swift` 等。

## Route proved native service clicks through their original endpoint

2026-11-02T15:55+08:00 · `0b8a34de98fe9c0a988cd4304d8a70c663d27fa8`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerUnit.swift`、`src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/NativeElementHitSystem.swift`、`src/backends/macos/Sources/Control/NativePointerRecipient.swift` 等。

## Retain original service pointer targets behind presenter hits

2026-11-02T16:45+08:00 · `19408cccff39f074cb849ae0649dcf3e662da17b`

源码或验证入口 `src/backends/macos/Sources/Control/NativeElementHitSystem.swift`、`src/backends/macos/Sources/Control/NativeElementPointerUnit.swift`、`src/backends/macos/Tests/Control/NativeCapturedPointerTests.swift`。

[同月目录](INDEX.md)
