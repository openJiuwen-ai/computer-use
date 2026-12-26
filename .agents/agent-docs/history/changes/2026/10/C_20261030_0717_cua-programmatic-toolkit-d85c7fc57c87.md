---
topics: ["window-observation", "build-runtime", "performance"]
sources: ["git:cua-programmatic-toolkit:d85c7fc57c87d7ff227e08264285ab41d4db4c57", "git:cua-programmatic-toolkit:2508dd2a6f5710917bf5b884044b633e1e489f7d", "git:cua-programmatic-toolkit:7e854e21c25c1d95a2647d25cedba46e0116ba69", "git:cua-programmatic-toolkit:1d34a4aa1ff137aebfc654565bddd8d4c17fd2d9", "git:cua-programmatic-toolkit:9453c18e63809c0e10f779f25df0bef47cca9374", "git:cua-programmatic-toolkit:565cfe0fba73a3fd20490a4ceca42ad9490c16d7", "git:cua-programmatic-toolkit:94cc9273d0a4bea412ed54bc5b38d8e89e7b30d0"]
---

# [macOS] 前身 · Refresh image gesture scopes without reading control content 等 7 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/interaction`、`src/backends`、`tests/sdk`、`src/session`、`docs/research`。

## Refresh image gesture scopes without reading control content

2026-10-30T07:17+08:00 · `d85c7fc57c87d7ff227e08264285ab41d4db4c57`

源码或验证入口 `src/interaction/write/ui/pipeline.py`、`tests/fixtures/v5-driver.py`、`tests/sdk/interaction/write/test_ui_image_membership.py`、`tests/sdk/interaction/write/test_image_pointer_directory_profile.py`。

## Record cached modal lifecycle facts under window-query diagnostics

2026-10-30T08:27+08:00 · `2508dd2a6f5710917bf5b884044b633e1e489f7d`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryTiming.swift`、`src/backends/macos/Tests/Runtime/test_window_query_timing.py` 等。

## Record cached modal lifecycle facts in window diagnostics

2026-10-30T08:30+08:00 · `7e854e21c25c1d95a2647d25cedba46e0116ba69`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryTiming.swift`、`src/backends/macos/Tests/Runtime/test_window_query_timing.py` 等。

## Keep observed window lifetimes across catalogue omissions

2026-10-30T09:13+08:00 · `1d34a4aa1ff137aebfc654565bddd8d4c17fd2d9`

源码或验证入口 `src/session/interfaces.py`、`tests/sdk/interaction/query/test_instance_evidence.py`、`tests/sdk/interaction/read/acquisition/images/test_observed_window_lifetime.py`。

## Preserve window lifetime across discovery gaps

2026-10-30T09:33+08:00 · `9453c18e63809c0e10f779f25df0bef47cca9374`

源码或验证入口 `src/session/interfaces.py`、`tests/sdk/interaction/query/test_instance_evidence.py`、`tests/sdk/interaction/read/acquisition/images/test_observed_window_lifetime.py`。

## Preserve decision facts in default observations

2026-10-30T18:29+08:00 · `565cfe0fba73a3fd20490a4ceca42ad9490c16d7`

源码或验证入口 `src/interaction/read/facts/decisions.py`、`src/interaction/read/facts/normalize.py`、`src/interaction/read/presentation/policy.py`、`src/interaction/read/presentation/compact.py` 等。

## diagnostics(macos): preserve replacement selection read evidence

2026-10-30T18:35+08:00 · `94cc9273d0a4bea412ed54bc5b38d8e89e7b30d0`

源码或验证入口 `src/backends/macos/Sources/Objects/AXRead.swift`、`src/backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementUnit.swift`、`src/backends/macos/Sources/Control/NativeReplacementDiagnostics.swift` 等。

[同月目录](INDEX.md)
