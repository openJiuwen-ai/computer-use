---
topics: ["input-routing", "architecture", "performance"]
sources: ["git:cua-programmatic-toolkit:0582d9d67c3ffeb3258f38eb4797d3e29c20a219", "git:cua-programmatic-toolkit:7463112be9c4ba89a7c724f3920d0d6a88c788af", "git:cua-programmatic-toolkit:fb8d9cc4ed2ce3012fc018e72aa6b2a231552dae", "git:cua-programmatic-toolkit:062f275c17bab2c269eab3aa1056f7f8ed88d590", "git:cua-programmatic-toolkit:600e4327b069cd2cb9d9ddc06a88d311b895dfc8", "git:cua-programmatic-toolkit:4659274c34322bf690d8fccff169e37ef1ee5fc9", "git:cua-programmatic-toolkit:602f41b94b496dd9bb5b97fc61311cc086741a15"]
---

# [Linux] 前身 · Rank negotiated write preparation by whole-route resources 等 7 项

2026-11-01 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests/sdk`、`src/native`、`tests`。

## Rank negotiated write preparation by whole-route resources

2026-11-01T03:02+08:00 · `0582d9d67c3ffeb3258f38eb4797d3e29c20a219`

源码或验证入口 `src/native/contracts.py`、`src/native/transport.py`、`src/protocol/execution.py`、`src/interaction/write/routes/policy.py` 等。

## Publish whole-route resources for native write contracts

2026-11-01T03:02+08:00 · `7463112be9c4ba89a7c724f3920d0d6a88c788af`

源码或验证入口 `src/interaction/write/diagnostics.py`、`src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Contracts/NativeIntent.swift`、`src/backends/macos/Sources/Contracts/NativeInputUnit.swift` 等。

## Bind keyboard input resources to selected native delivery

2026-11-01T03:02+08:00 · `fb8d9cc4ed2ce3012fc018e72aa6b2a231552dae`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardResources.swift`、`src/backends/macos/Sources/Control/Routes/Passes/BuildNativeKeyboardRoute.swift`、`src/backends/macos/Tests/Control/NativeKeyboardResourcesTests.swift`、`src/backends/macos/Tests/Runtime/test_keyboard_boundary_projection.py`。

## Declare Linux whole-route input resources

2026-11-01T03:36+08:00 · `062f275c17bab2c269eab3aa1056f7f8ed88d590`

源码或验证入口 `src/backends/linux/src/computer_use_linux/runtime/native.py`、`src/backends/linux/src/computer_use_linux/control/pipeline.py`、`src/backends/linux/src/computer_use_linux/control/native_text.py`、`src/backends/linux/src/computer_use_linux/control/native_paste.py` 等。

## Declare Linux whole-route input resources

2026-11-01T03:48+08:00 · `600e4327b069cd2cb9d9ddc06a88d311b895dfc8`

源码或验证入口 `src/backends/linux/src/computer_use_linux/runtime/native.py`、`src/backends/linux/src/computer_use_linux/control/pipeline.py`、`src/backends/linux/src/computer_use_linux/control/native_text.py`、`src/backends/linux/src/computer_use_linux/control/native_paste.py` 等。

## Diagnose pointer selection preparation from cached results

2026-11-01T04:52+08:00 · `4659274c34322bf690d8fccff169e37ef1ee5fc9`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/NativePointerSelectionDiagnostics.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Control/NativeReplacementTests.swift` 等。

## Prefer ready directed toggle clicks within their resource tier

2026-11-01T05:01+08:00 · `602f41b94b496dd9bb5b97fc61311cc086741a15`

源码或验证入口 `src/interaction/write/routes/selection/candidates.py`、`tests/fixtures/v5-driver.py`、`tests/sdk/interaction/write/test_click_pipeline.py`、`tests/integration/sdk/test_ready_physical_click_client.py` 等。

[同月目录](INDEX.md)
