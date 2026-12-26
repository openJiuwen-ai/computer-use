---
topics: ["input-routing", "architecture", "verification", "window-observation", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:9d4fba49944e089c4e0f74f342a0dc133d428234", "git:cua-programmatic-toolkit:eb0e31ebab734be06bc1d8e12ed8dd1a6f19702e", "git:cua-programmatic-toolkit:62d91d5d927fcec2704c4c891ba6a57630737043", "git:cua-programmatic-toolkit:6f415ccaf28aaaccc0cf8af734700030f8a3d74c", "git:cua-programmatic-toolkit:c4fbe49c2fda2cd7a98faf9085f95dcc0a285f50", "git:cua-programmatic-toolkit:6227c32fc27b360555d02cd75a699f280e2dfc05", "git:cua-programmatic-toolkit:3aa442f461a5bbd8ae410c15f65d7fa9890650e1"]
---

# 前身 · Qualify exact-owner keyboard replacement contracts 等 7 项

2026-11-01 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests/sdk`、`src/native`、`docs/api`。

## Qualify exact-owner keyboard replacement contracts

2026-11-01T07:54+08:00 · `9d4fba49944e089c4e0f74f342a0dc133d428234`

源码或验证入口 `src/native/contracts.py`、`src/native/transport.py`、`src/protocol/execution.py`、`src/interaction/write/routes/policy.py` 等。

## Expose pointer preparation intent and native test ports

2026-11-01T08:06+08:00 · `eb0e31ebab734be06bc1d8e12ed8dd1a6f19702e`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/Routes/Passes/BuildNativePointerFocusRoute.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift`、`tests/run_macos.py` 等。

## Qualify bounded keyboard full replacement independently of AX text setters

2026-11-01T08:06+08:00 · `62d91d5d927fcec2704c4c891ba6a57630737043`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardReplacementEligibility.swift`、`tests/run_macos.py` 等。

## Negotiate per-primitive keyboard full replacement eligibility

2026-11-01T08:06+08:00 · `6f415ccaf28aaaccc0cf8af734700030f8a3d74c`

源码或验证入口 `src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Contracts/NativeIntent.swift`、`src/backends/macos/Sources/Runtime/NativeOperation.swift`、`src/backends/macos/Sources/Contracts/NativeEditingQualification.swift` 等。

## Qualify exact-owner keyboard replacement contracts

2026-11-01T08:06+08:00 · `c4fbe49c2fda2cd7a98faf9085f95dcc0a285f50`

源码或验证入口 `src/native/contracts.py`、`src/native/transport.py`、`src/protocol/execution.py`、`src/interaction/write/routes/policy.py` 等。

## Keep unspecified pointer preparation fixture metadata unknown

2026-11-01T08:10+08:00 · `6227c32fc27b360555d02cd75a699f280e2dfc05`

源码或验证入口 `src/backends/macos/Tests/Control/NativePointerSelectionPlanTests.swift`。

## Require failure for the existing unknown pointer release case

2026-11-01T09:59+08:00 · `3aa442f461a5bbd8ae410c15f65d7fa9890650e1`

源码或验证入口 `src/backends/macos/Tests/Control/NativePointerTests.swift`。

[同月目录](INDEX.md)
