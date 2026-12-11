---
topics: ["target-binding", "window-observation", "input-routing", "performance"]
sources: ["git:cua-programmatic-toolkit:57c800a3a65b8de281a81b09458aace168266006", "git:cua-programmatic-toolkit:51c466b6040999b7a988949261f8bd570bf3f05a", "git:cua-programmatic-toolkit:73c90909b9be8ef2df546d5787e508e8341b4b33", "git:cua-programmatic-toolkit:9c906b4b83077d7ef222ff9a21f19faf5855e472", "git:cua-programmatic-toolkit:899103324cbe1bfe6ac3b9878e8c96a1a26f7077", "git:cua-programmatic-toolkit:e727b0b6acbc6ba2a05bc2b2c78b5c76166e352a", "git:cua-programmatic-toolkit:7876c8e43d49e37cf3f02fa9bb438afa26030809"]
---

# [macOS] 前身 · [control] Prepare editable combo receivers and retain attached menu action scope 等 7 项

2026-10-29 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests`。

## [control] Prepare editable combo receivers and retain attached menu action scope

2026-10-29T13:58+08:00 · `57c800a3a65b8de281a81b09458aace168266006`

## macos: isolate passive keyboard refusal diagnostics

2026-10-29T19:08+08:00 · `51c466b6040999b7a988949261f8bd570bf3f05a`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardDiagnostics.swift`、`src/backends/macos/Tests/Control/NativeKeyboardDiagnosticsTests.swift`。

## macos: add passive readiness refusal diagnostics on 49ec

2026-10-29T21:02+08:00 · `73c90909b9be8ef2df546d5787e508e8341b4b33`

Cache the existing readiness result once and record its cached admission facts
only after rejection when COMPUTER_USE_DIAGNOSE_KEYBOARD_REFUSAL=1.

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDiagnostics.swift`、`src/backends/macos/Tests/Control/NativeKeyboardDiagnosticsTests.swift`。

## macos: add passive readiness refusal diagnostics on 49ec

2026-10-29T21:22+08:00 · `9c906b4b83077d7ef222ff9a21f19faf5855e472`

Cache the existing readiness result once and record its cached admission facts
only after rejection when COMPUTER_USE_DIAGNOSE_KEYBOARD_REFUSAL=1.

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDiagnostics.swift`、`src/backends/macos/Tests/Control/NativeKeyboardDiagnosticsTests.swift`。

## Log cached native identity refusals without extra queries

2026-10-29T22:57+08:00 · `899103324cbe1bfe6ac3b9878e8c96a1a26f7077`

源码或验证入口 `src/backends/macos/Sources/Objects/NativeElementInspection.swift`、`src/backends/macos/Sources/Objects/AXIdentityRefusalDiagnostics.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Objects/AXIdentityRefusalDiagnosticsTests.swift`。

## Log cached native identity refusals without extra queries

2026-10-29T23:10+08:00 · `e727b0b6acbc6ba2a05bc2b2c78b5c76166e352a`

源码或验证入口 `src/backends/macos/Sources/Objects/NativeElementInspection.swift`、`src/backends/macos/Sources/Objects/AXIdentityRefusalDiagnostics.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Objects/AXIdentityRefusalDiagnosticsTests.swift`。

## Record cached macOS menu containment refusal witnesses

2026-10-29T23:15+08:00 · `7876c8e43d49e37cf3f02fa9bb438afa26030809`

源码或验证入口 `src/backends/macos/Sources/Windowing/NativeScopeResolver.swift`、`src/backends/macos/Sources/Windowing/NativeMenuMembershipDiagnostics.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Windowing/NativeMenuMembershipDiagnosticsTests.swift`。

[同月目录](INDEX.md)
