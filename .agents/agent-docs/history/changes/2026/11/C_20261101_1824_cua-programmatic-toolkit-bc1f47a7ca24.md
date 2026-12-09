---
topics: ["input-routing", "foreground", "architecture", "window-observation"]
sources: ["git:cua-programmatic-toolkit:bc1f47a7ca2408d6063f0e85c19a0f76c7de3f48", "git:cua-programmatic-toolkit:07c1db7efe10bca188cdd604ee1af0521f25feb0", "git:cua-programmatic-toolkit:f19b1525cf99206fb91f93770c17f6922eecba61", "git:cua-programmatic-toolkit:ee8416ef72afd0aefadc8ec89c58848a27f89695", "git:cua-programmatic-toolkit:80b7603b8f86c28178d208f28c44c02fbdb0b0d4", "git:cua-programmatic-toolkit:bd2a46faaaf98047a11a491a8f7c6c2b3886c7ad", "git:cua-programmatic-toolkit:2106e0fb01d02c8c00f2c023669278e3172d1046"]
---

# 前身 · Separate Combo focus preparation from text replacement capability 等 7 项

2026-11-01 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests/fixtures`、`tests/sdk`、`src/native`。

## Separate Combo focus preparation from text replacement capability

2026-11-01T18:24+08:00 · `bc1f47a7ca2408d6063f0e85c19a0f76c7de3f48`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`tests/run_macos.py`、`tests/fixtures/native-combo-focus-preparation.json`、`tests/sdk/native/test_combo_focus_preparation_contract.py` 等。

## Extract pointer focus contract selection without changing admission

2026-11-01T19:01+08:00 · `07c1db7efe10bca188cdd604ee1af0521f25feb0`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift`、`src/backends/macos/Tests/Control/NativePointerFocusTests.swift`。

## Separate Combo focus preparation from text replacement capability

2026-11-01T19:01+08:00 · `f19b1525cf99206fb91f93770c17f6922eecba61`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`tests/run_macos.py`、`tests/fixtures/native-combo-focus-preparation.json`、`tests/sdk/native/test_combo_focus_preparation_contract.py` 等。

## Qualify original-element keyboard insertion without changing editability facts

2026-11-01T19:38+08:00 · `ee8416ef72afd0aefadc8ec89c58848a27f89695`

源码或验证入口 `src/native/port.py`、`src/native/contracts.py`、`src/native/transport.py`、`src/protocol/execution.py` 等。

## Qualify original-element keyboard insertion without changing editability facts

2026-11-01T19:39+08:00 · `80b7603b8f86c28178d208f28c44c02fbdb0b0d4`

源码或验证入口 `src/native/port.py`、`src/native/contracts.py`、`src/native/transport.py`、`src/protocol/execution.py` 等。

## Qualify original keyboard insertion without AX setter authority

2026-11-01T19:55+08:00 · `bd2a46faaaf98047a11a491a8f7c6c2b3886c7ad`

源码或验证入口 `src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Read/ReadPipeline.swift`、`src/backends/macos/Sources/Contracts/NativeIntent.swift`、`src/backends/macos/Sources/Runtime/NativeOperation.swift` 等。

## Qualify original keyboard insertion without AX setter authority

2026-11-01T19:56+08:00 · `2106e0fb01d02c8c00f2c023669278e3172d1046`

源码或验证入口 `src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Read/ReadPipeline.swift`、`src/backends/macos/Sources/Contracts/NativeIntent.swift`、`src/backends/macos/Sources/Runtime/NativeOperation.swift` 等。

[同月目录](INDEX.md)
