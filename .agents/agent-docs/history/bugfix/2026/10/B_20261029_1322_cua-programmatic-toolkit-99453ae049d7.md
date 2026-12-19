---
topics: ["input-routing", "foreground", "verification", "architecture"]
sources: ["git:cua-programmatic-toolkit:99453ae049d797f32c4405a32f949f49ace6ffb5", "git:cua-programmatic-toolkit:924bcf9002a343ff07d60891a549c7499ed440f6", "git:cua-programmatic-toolkit:c8ed83d28155a823c974edd19eb87f1594d0df66", "git:cua-programmatic-toolkit:ddf3afb8133bbbc7092d99669a2ee1d62cdadddf"]
---

# [macOS] 前身 · fix(macos): offer verified pointer focus for editable combos 等 4 项

2026-10-29 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/backends`、`tests/integration`、`tests`、`tests/sdk`。

## fix(macos): offer verified pointer focus for editable combos

2026-10-29T13:22+08:00 · `99453ae049d797f32c4405a32f949f49ace6ffb5`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift`、`tests/run_macos.py`、`tests/sdk/interaction/write/test_execution_engine.py` 等。

## fix(macos): revalidate combo editing before pointer preparation

2026-10-29T13:32+08:00 · `924bcf9002a343ff07d60891a549c7499ed440f6`

源码或验证入口 `src/backends/macos/Sources/Contracts/NativeInputUnit.swift`、`src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/Routes/NativeRoutePipeline.swift`、`src/backends/macos/Sources/Control/Routes/Passes/BuildNativePointerFocusRoute.swift` 等。

## test: align discovery imports and fixed-root keyboard contracts

2026-10-29T18:12+08:00 · `c8ed83d28155a823c974edd19eb87f1594d0df66`

源码或验证入口 `tests/integration/sdk/test_native_client.py`、`tests/backends/windows/test_windows_explicit_scope_native.py`、`tests/backends/windows/test_windows_target_identity_native.py`、`tests/backends/windows/test_windows_keyboard_read_identity_native.py`。

## [tests] Align discovery imports and fixed-root keyboard contracts

2026-10-29T18:14+08:00 · `ddf3afb8133bbbc7092d99669a2ee1d62cdadddf`

源码或验证入口 `tests/integration/sdk/test_native_client.py`、`tests/backends/windows/test_windows_explicit_scope_native.py`、`tests/backends/windows/test_windows_target_identity_native.py`、`tests/backends/windows/test_windows_keyboard_read_identity_native.py`。

[同月目录](INDEX.md)
