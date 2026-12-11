---
topics: ["target-binding", "window-observation", "agent-integration", "build-runtime", "input-routing"]
sources: ["git:cua-programmatic-toolkit:b7ab009ba8b263169d74fadfa68d4ebafd1bb244", "git:cua-programmatic-toolkit:5e99d888a4e492d95b278d92e20f8c50cccad681", "git:cua-programmatic-toolkit:d736cd2b7f9ca16c39590a8a76abeda548eb4d96"]
---

# 前身 · fix(mcp): retain controlled Windows worker startup refusals 等 3 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`integrations`、`docs/design`、`tests/integrations`、`tests`。

## fix(mcp): retain controlled Windows worker startup refusals

2026-10-30T06:38+08:00 · `b7ab009ba8b263169d74fadfa68d4ebafd1bb244`

源码或验证入口 `integrations/mcp/session.py`、`integrations/mcp/windows_worker.py`、`tests/integrations/mcp/test_worker_failures.py`。

## fix(macos): preserve scoped keyboard receiver through preparation

2026-10-30T16:22+08:00 · `5e99d888a4e492d95b278d92e20f8c50cccad681`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDelivery.swift`、`src/backends/macos/Sources/Control/NativeReceiverContinuity.swift`、`src/backends/macos/Sources/Control/NativeScopedKeyboardPreparation.swift` 等。

## fix(macos): retain recovered scoped receiver proof before preparation

2026-10-30T16:47+08:00 · `d736cd2b7f9ca16c39590a8a76abeda548eb4d96`

源码或验证入口 `src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDelivery.swift`、`src/backends/macos/Sources/Control/Routes/Passes/BuildNativeKeyboardRoute.swift`、`src/backends/macos/Tests/README.md` 等。

[同月目录](INDEX.md)
