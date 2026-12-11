---
topics: ["foreground", "window-observation"]
sources: ["git:cua-programmatic-toolkit:fc3e3528230487abfa0e03dcb93588e88535d3c3", "git:cua-programmatic-toolkit:7a7333f0add4b41a276f640b85d528b4eeaec4ec", "git:cua-programmatic-toolkit:5ae7765487ec94ef97db125701cafa98daa2ffb5", "git:cua-programmatic-toolkit:cef74d337806c4391ba4b3b04eac1fead23b3730"]
---

# 前身 · Validate transient desktop children against the captured focused window 等 4 项

2026-11-03 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/design`、`tests`。

## Validate transient desktop children against the captured focused window

2026-11-03T00:35+08:00 · `fc3e3528230487abfa0e03dcb93588e88535d3c3`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopInputEvidence.swift`、`src/backends/macos/Sources/Windowing/NativeScopeResolver.swift`、`src/backends/macos/Sources/Capture/DesktopKeyboardEvidence.swift`、`src/backends/macos/Sources/Capture/DesktopKeyboardChildEvidence.swift` 等。

## Prepare foreground menu documents through focus first

2026-11-03T06:24+08:00 · `7a7333f0add4b41a276f640b85d528b4eeaec4ec`

源码或验证入口 `src/backends/macos/Sources/Control/NativeMenuUnit.swift`、`src/backends/macos/Sources/Control/Prepare/Menu/NativeMenuDocumentPreparation.swift`、`tests/run_macos.py`、`src/backends/macos/Tests/Control/NativeMenuCommandTests.swift` 等。

## Prove the exact host projection of a SavePanel service focus before continuing

2026-11-03T19:03+08:00 · `5ae7765487ec94ef97db125701cafa98daa2ffb5`

源码或验证入口 `src/backends/macos/Sources/Control/NativeSavePanelPathContinuation.swift`、`src/backends/macos/Tests/Control/NativeSavePanelPathContinuationTests.swift`、`docs/design/pipelines.md`。

## Prove a one-time native service focus change before the next unposted scalar

2026-11-03T19:50+08:00 · `cef74d337806c4391ba4b3b04eac1fead23b3730`

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/BackgroundEvents.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeSavePanelPathContinuation.swift` 等。

[同月目录](INDEX.md)
