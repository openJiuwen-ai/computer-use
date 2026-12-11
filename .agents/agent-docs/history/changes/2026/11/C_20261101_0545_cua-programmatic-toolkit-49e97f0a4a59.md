---
topics: ["input-routing", "verification", "window-observation"]
sources: ["git:cua-programmatic-toolkit:49e97f0a4a5968e16611f299bf2e99f4dd3a6d21", "git:cua-programmatic-toolkit:c5ad7d92cd20f3db61cfc95de0c168b7a8540774", "git:cua-programmatic-toolkit:4bd6a30bc630aa6ee92c564d0489d25190696914", "git:cua-programmatic-toolkit:57b8f085529658a1d0b430b285c1126bfffa4850", "git:cua-programmatic-toolkit:be2729f531c433cf50a1887e0b9f08743ee594d7", "git:cua-programmatic-toolkit:8cd44716f5e56d140c6415016807a60596eebcf0", "git:cua-programmatic-toolkit:efaeb85059f0f840b72e4489ddb51d3ebc5033aa"]
---

# 前身 · Make shared-mode click fixtures explicit 等 7 项

2026-11-01 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/sdk`、`src/interaction`、`tests/fixtures`、`tests/integration`。

## Make shared-mode click fixtures explicit

2026-11-01T05:45+08:00 · `49e97f0a4a5968e16611f299bf2e99f4dd3a6d21`

源码或验证入口 `tests/sdk/interaction/write/test_click_pipeline.py`、`tests/sdk/interaction/write/test_ready_physical_click_preference.py`。

## Make shared-mode click fixtures explicit

2026-11-01T05:46+08:00 · `c5ad7d92cd20f3db61cfc95de0c168b7a8540774`

源码或验证入口 `tests/sdk/interaction/write/test_click_pipeline.py`、`tests/sdk/interaction/write/test_ready_physical_click_preference.py`。

## Prefer ready directed toggle clicks within their resource tier

2026-11-01T06:27+08:00 · `4bd6a30bc630aa6ee92c564d0489d25190696914`

源码或验证入口 `src/interaction/write/routes/selection/candidates.py`、`tests/fixtures/v5-driver.py`、`tests/integration/sdk/test_ready_physical_click_client.py`、`tests/sdk/interaction/write/test_ready_directed_toggle_preference.py`。

## Expose pointer preparation intent and native test ports

2026-11-01T06:45+08:00 · `57b8f085529658a1d0b430b285c1126bfffa4850`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/Routes/Passes/BuildNativePointerFocusRoute.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift`、`tests/run_macos.py` 等。

## Qualify bounded keyboard full replacement independently of AX text setters

2026-11-01T07:22+08:00 · `be2729f531c433cf50a1887e0b9f08743ee594d7`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardReplacementEligibility.swift`、`tests/run_macos.py` 等。

## Keep toggle selection grounded in native route evidence

2026-11-01T07:23+08:00 · `8cd44716f5e56d140c6415016807a60596eebcf0`

源码或验证入口 `src/interaction/write/routes/selection/candidates.py`、`tests/fixtures/v5-driver.py`、`tests/integration/sdk/test_ready_physical_click_client.py`、`tests/sdk/interaction/write/test_ready_directed_toggle_preference.py`。

## Negotiate per-primitive keyboard full replacement eligibility

2026-11-01T07:49+08:00 · `efaeb85059f0f840b72e4489ddb51d3ebc5033aa`

源码或验证入口 `src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Contracts/NativeIntent.swift`、`src/backends/macos/Sources/Runtime/NativeOperation.swift`、`src/backends/macos/Sources/Contracts/NativeEditingQualification.swift` 等。

[同月目录](INDEX.md)
