---
topics: ["target-binding", "input-routing", "foreground", "window-observation"]
sources: ["git:computer-use:dcf3fad09da4b0e06785e59738003f1efb73457e", "git:computer-use:78c4d49edd55425a9008b1f3b852c1fd377006ed", "git:computer-use:8adb88e8fcdcb07762fe89e29d044a758a83c537"]
---

# [macOS] SDK · [macOS] Revalidate the retained clipping context 等 3 项

2026-11-08 的本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `os_adapter/macos`、`tests/native`、`interface_adapter/mcp`、`tests/unit_tests`。

## [macOS] Revalidate the retained clipping context

2026-11-08T09:51+08:00 · `dcf3fad09da4b0e06785e59738003f1efb73457e`

Chrome can return an adjacent row instead of the passive ancestor at the same clipped coordinate between offer inspection and native execution.
The native regression captures the observed transition and rejects separate same-window and same-viewport branches. The isolated macOS driver is rebuilt for a new live cohort.

源码或验证入口 `os_adapter/macos/Sources/Control/Click/NativeClickClippedLeaf.swift`、`tests/native/macos/Control/NativeWindowScrollExposureTests.swift`。

## [macOS] Explain scoped Web Unicode typing refusal

2026-11-08T13:54+08:00 · `78c4d49edd55425a9008b1f3b852c1fd377006ed`

Reuse the sampled Web transport refusal for the exact window insert when it is the sole blocked candidate. Keep admission and dispatch intact, and document explicit paste for literal text at a confirmed editable target.

源码或验证入口 `interface_adapter/mcp/instructions.py`、`os_adapter/macos/Sources/Control/NativeKeyboardUnit.swift`、`os_adapter/macos/Sources/Control/NativeKeyboardDelivery.swift`、`os_adapter/macos/Sources/Control/InputContext/NativeInputContextModel.swift` 等。

## Skip document reselection for a confirmed foreground menu receiver

2026-11-08T15:33+08:00 · `8adb88e8fcdcb07762fe89e29d044a758a83c537`

The native menu offer could be ready while execution eagerly required a bounded sheet graph to select the already-current document. Reuse the current foreground receiver proof and leave menu tracking and final input scope checks in place.

源码或验证入口 `os_adapter/macos/Sources/Control/NativeMenuUnit.swift`、`tests/native/macos/Control/NativeActionDocumentTests.swift`。

[同月目录](INDEX.md)
