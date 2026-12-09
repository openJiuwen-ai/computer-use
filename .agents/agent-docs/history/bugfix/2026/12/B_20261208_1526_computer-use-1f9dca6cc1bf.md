---
topics: ["project-evolution"]
sources: ["git:computer-use:1f9dca6cc1bf9345293e0166d5da12feb3b720dc", "git:computer-use:b83b93a8004f31a0003a3ab38c38f8f404d5bbbb", "git:computer-use:171baa21833ab714b8668c905618d2f05ef9d7b8", "git:computer-use:290e37ef1aeb0b2d29ddf8a24914270771cb0462"]
---

# [macOS] SDK · Merge remote-tracking branch 'upstream/develop' into codex/os-omni-macos-fixes 等 4 项

2026-12-08 的本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `os_adapter/macos`、`interface_adapter/mcp`、`computer_use_agent`、`tests/unit_tests`、`computer_use_engine/interaction`。

## Merge remote-tracking branch 'upstream/develop' into codex/os-omni-macos-fixes

2026-12-08T15:26+08:00 · `1f9dca6cc1bf9345293e0166d5da12feb3b720dc`

## fix: keep numeric text input on its writable field

2026-12-08T16:01+08:00 · `b83b93a8004f31a0003a3ab38c38f8f404d5bbbb`

源码或验证入口 `computer_use_engine/interaction/write/resolution/receiver.py`、`tests/regression/test_confirmed_text_receiver_evidence.py`。

## fix: discover published procedures in the selected application scope

2026-12-08T16:30+08:00 · `171baa21833ab714b8668c905618d2f05ef9d7b8`

源码或验证入口 `computer_use_agent/rails.py`、`computer_use_agent/connection.py`、`interface_adapter/mcp/runtime.py`、`interface_adapter/mcp/instructions.py` 等。

## fix: keep literal input on the editor that owns the autocomplete caret

2026-12-08T18:21+08:00 · `290e37ef1aeb0b2d29ddf8a24914270771cb0462`

When a virtual menu item reports focus, resolve its live document selection back to the retained editor before continuing the layout-key sequence.
Validated both element and window typing, an independently focused text field, and the macOS native regression suite.

源码或验证入口 `os_adapter/macos/Sources/Control/NativeKeyboardUnit.swift`、`os_adapter/macos/Sources/Control/NativeReceiverRelation.swift`、`os_adapter/macos/Sources/Control/NativeKeyboardRecipient.swift`、`os_adapter/macos/Sources/Control/NativeReceiverContinuity.swift` 等。

[同月目录](INDEX.md)
