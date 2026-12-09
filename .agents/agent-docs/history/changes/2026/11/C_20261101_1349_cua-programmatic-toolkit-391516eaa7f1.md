---
topics: ["target-binding", "input-routing", "performance", "window-observation", "verification"]
sources: ["git:cua-programmatic-toolkit:391516eaa7f1e3277037cecc02133df9e2be77db", "git:cua-programmatic-toolkit:cf7a73ace52a3cf57e9d07c15336ff30f58fbd25", "git:cua-programmatic-toolkit:dc42bcb718ded1250c3c3106dc35857ad31c038d", "git:cua-programmatic-toolkit:51f8d80a548c2036b023c7106431c4ddeea0a6d6", "git:cua-programmatic-toolkit:e3b2728b344765cfe979f4f35b67e86c351c9f1f", "git:cua-programmatic-toolkit:5eee2d69234490774cfb5a486d2fd5d1b28f6f8e", "git:cua-programmatic-toolkit:d2c007156ddcc12dd271b16be42737e8e61bfbda"]
---

# 前身 · Expose cached keyboard readiness refusal witnesses 等 7 项

2026-11-01 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests/fixtures`、`docs/api`、`tests/sdk`。

## Expose cached keyboard readiness refusal witnesses

2026-11-01T13:49+08:00 · `391516eaa7f1e3277037cecc02133df9e2be77db`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardDiagnostics.swift`、`src/backends/macos/Tests/Runtime/test_source_architecture.py`、`src/backends/macos/Tests/Control/NativeKeyboardDiagnosticsTests.swift`。

## Capture insertion readiness refusals for opt-in details

2026-11-01T14:19+08:00 · `cf7a73ace52a3cf57e9d07c15336ff30f58fbd25`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnitAccess.swift`、`src/backends/macos/Sources/Control/NativeKeyboardRefusalDetails.swift`、`src/backends/macos/Tests/Runtime/test_keyboard_boundary_projection.py` 等。

## Align observation regressions with retained action and diff contracts

2026-11-01T17:20+08:00 · `dc42bcb718ded1250c3c3106dc35857ad31c038d`

源码或验证入口 `tests/integrations/mcp/test_v6_observations.py`、`tests/integration/sdk/test_control_semantics.py`。

## Align observation regressions with retained action and diff contracts

2026-11-01T17:22+08:00 · `51f8d80a548c2036b023c7106431c4ddeea0a6d6`

源码或验证入口 `tests/integrations/mcp/test_v6_observations.py`、`tests/integration/sdk/test_control_semantics.py`。

## Retain receiver-pending insertion keys for preparation without body authority

2026-11-01T20:31+08:00 · `e3b2728b344765cfe979f4f35b67e86c351c9f1f`

源码或验证入口 `src/interaction/write/routes/selection/admission.py`、`src/interaction/write/routes/selection/passes/filter_route_history_policy.py`、`tests/sdk/native/test_keyboard_insertion_preparation.py`、`tests/fixtures/native-keyboard-insertion-pending-receiver.json` 等。

## Retain receiver-pending insertion keys for preparation without body authority

2026-11-01T20:32+08:00 · `5eee2d69234490774cfb5a486d2fd5d1b28f6f8e`

源码或验证入口 `src/interaction/write/routes/selection/admission.py`、`src/interaction/write/routes/selection/passes/filter_route_history_policy.py`、`tests/sdk/native/test_keyboard_insertion_preparation.py`、`tests/fixtures/native-keyboard-insertion-pending-receiver.json` 等。

## Retain receiver-pending insertion keys for preparation without body authority

2026-11-01T20:51+08:00 · `d2c007156ddcc12dd271b16be42737e8e61bfbda`

源码或验证入口 `src/interaction/write/routes/selection/admission.py`、`src/interaction/write/routes/selection/passes/filter_route_history_policy.py`、`tests/sdk/native/test_keyboard_insertion_preparation.py`、`tests/fixtures/native-keyboard-insertion-pending-receiver.json` 等。

[同月目录](INDEX.md)
