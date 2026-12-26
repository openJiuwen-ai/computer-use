---
topics: ["input-routing", "foreground", "window-observation", "verification", "performance"]
sources: ["git:cua-programmatic-toolkit:f453b264bb1bc405e0ce719358f20592f5f091e6", "git:cua-programmatic-toolkit:64c25f6d818ab7feec70b60f2063da4c41d7c479", "git:cua-programmatic-toolkit:c9d6fcb93bf22cc2e801b1e00d0e836b3e5807ac", "git:cua-programmatic-toolkit:74a01e7add94f9f812f245327c01f3e4829d840b", "git:cua-programmatic-toolkit:2d08ba01b40082ea2e90bc0c4b6b619f5c9bae8c", "git:cua-programmatic-toolkit:9b3dbcf9df6a61f4320077357043e05d9cf8124e", "git:cua-programmatic-toolkit:6728bd23c3f24a514121bcccee15272ca5e186e2"]
---

# [macOS] 前身 · Allow selected modal HID clicks to prepare their original foreground window 等 7 项

2026-11-02 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/fixtures`、`tests/backends`、`docs/api`、`docs/design`。

## Allow selected modal HID clicks to prepare their original foreground window

2026-11-02T09:06+08:00 · `f453b264bb1bc405e0ce719358f20592f5f091e6`

源码或验证入口 `src/native/transport.py`、`src/protocol/execution.py`、`src/interaction/write/routes/policy.py`、`src/backends/macos/Sources/Runtime/Driver.swift` 等。

## Connect the AppKit paste fixture text system before qualification

2026-11-02T11:41+08:00 · `64c25f6d818ab7feec70b60f2063da4c41d7c479`

源码或验证入口 `tests/backends/macos/test_appkit_paste_consumer_probe.py`、`src/backends/macos/Tests/Acceptance/AppKitPasteConsumerProbe/README.md`、`src/backends/macos/Tests/Acceptance/AppKitPasteConsumerProbe/ProbeMain.swift`、`src/backends/macos/Tests/Acceptance/AppKitPasteConsumerProbe/ConsumerRecorder.swift`。

## Keep held window drags independent of keyboard focus transfers

2026-11-02T11:53+08:00 · `c9d6fcb93bf22cc2e801b1e00d0e836b3e5807ac`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerUnit.swift`、`tests/fixtures/NativePointerProbe.swift`、`src/backends/macos/Tests/Control/NativePointerTests.swift`、`src/backends/macos/Tests/Control/NativePointerDeliveryTests.swift`。

## Connect the AppKit paste fixture text system before qualification

2026-11-02T11:56+08:00 · `74a01e7add94f9f812f245327c01f3e4829d840b`

源码或验证入口 `tests/backends/macos/test_appkit_paste_consumer_probe.py`、`src/backends/macos/Tests/Acceptance/AppKitPasteConsumerProbe/README.md`、`src/backends/macos/Tests/Acceptance/AppKitPasteConsumerProbe/ProbeMain.swift`、`src/backends/macos/Tests/Acceptance/AppKitPasteConsumerProbe/ConsumerRecorder.swift`。

## Keep held window drags independent of keyboard focus transfers

2026-11-02T11:58+08:00 · `2d08ba01b40082ea2e90bc0c4b6b619f5c9bae8c`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerUnit.swift`、`tests/fixtures/NativePointerProbe.swift`、`src/backends/macos/Tests/Control/NativePointerTests.swift`、`src/backends/macos/Tests/Control/NativePointerDeliveryTests.swift`。

## Accept exposed click targets after a slow viewport readback

2026-11-02T12:16+08:00 · `9b3dbcf9df6a61f4320077357043e05d9cf8124e`

源码或验证入口 `src/backends/macos/Sources/Control/NativeElementPointerUnit.swift`、`src/backends/macos/Sources/Control/NativeElementPointerSystem.swift`、`src/backends/macos/Sources/Control/Click/Passes/ScrollNativeClickTarget.swift`、`tests/fixtures/ScrollProbe.swift` 等。

## Accept exposed click targets after a slow viewport readback

2026-11-02T12:21+08:00 · `6728bd23c3f24a514121bcccee15272ca5e186e2`

源码或验证入口 `src/backends/macos/Sources/Control/NativeElementPointerUnit.swift`、`src/backends/macos/Sources/Control/NativeElementPointerSystem.swift`、`src/backends/macos/Sources/Control/Click/Passes/ScrollNativeClickTarget.swift`、`tests/fixtures/ScrollProbe.swift` 等。

[同月目录](INDEX.md)
