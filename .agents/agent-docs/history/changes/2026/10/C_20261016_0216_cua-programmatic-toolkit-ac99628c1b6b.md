---
topics: ["foreground", "window-observation"]
sources: ["git:cua-programmatic-toolkit:ac99628c1b6ba63d3bc4ecbba6e5dbeb6d28ac32", "git:cua-programmatic-toolkit:4430d5abe56b8d7e07b5eab12fb785008857ffd5", "git:cua-programmatic-toolkit:36f444e0262758d7286ec3f962e18278a4d6be6a", "git:cua-programmatic-toolkit:a9985c1e5385fdce6e993b30d172c45ad2a575ad", "git:cua-programmatic-toolkit:ce5721add35ee123346864e9881a974e16d12b5b", "git:cua-programmatic-toolkit:69aacd59f13be42314b14f57587ede8f6a83ca0d", "git:cua-programmatic-toolkit:1c167c9e7c3f0f3d6b96b468805ff22d5388fb36"]
---

# [macOS] 前身 · [read] Expose reported window focus without changing selection 等 7 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs/status`、`backends`、`docs/design`、`src/computer_use`、`tests`。

## [read] Expose reported window focus without changing selection

2026-10-16T02:16+08:00 · `ac99628c1b6ba63d3bc4ecbba6e5dbeb6d28ac32`

源码或验证入口 `src/computer_use/observation/app.py`、`src/computer_use/protocol/directory.py`、`tools/acceptance/v5-interaction-surfaces.py`、`backends/macos/Sources/Read/NativeDirectory.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ac99628c1b6ba63d3bc4ecbba6e5dbeb6d28ac32)

## [control] Collect focus ancestry only for input-context inspection

2026-10-16T02:35+08:00 · `4430d5abe56b8d7e07b5eab12fb785008857ffd5`

源码或验证入口 `tools/acceptance/v5-selected-text.py`、`backends/macos/Sources/Runtime/NativeExecution.swift`、`backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`backends/macos/Sources/Shared/NativeReceiverSnapshot.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4430d5abe56b8d7e07b5eab12fb785008857ffd5)

## [control] Record file-panel focus comparison with Codex

2026-10-16T02:51+08:00 · `36f444e0262758d7286ec3f962e18278a4d6be6a`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/36f444e0262758d7286ec3f962e18278a4d6be6a)

## [read] Explain and refresh macOS window shells without activation

2026-10-16T03:11+08:00 · `a9985c1e5385fdce6e993b30d172c45ad2a575ad`

源码或验证入口 `src/computer_use/observation/app.py`、`tools/acceptance/v5-window-shell.py`、`src/computer_use/observation/loading.py`、`tests/test_app_loading.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a9985c1e5385fdce6e993b30d172c45ad2a575ad)

## [read] Clarify application focus outside the observed window

2026-10-16T05:51+08:00 · `ce5721add35ee123346864e9881a974e16d12b5b`

源码或验证入口 `src/computer_use/observation/app.py`、`tests/test_app_observation.py`、`docs/design/execution-backend-sdd.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ce5721add35ee123346864e9881a974e16d12b5b)

## [read] Validate cross-window focus context on native popovers

2026-10-16T05:56+08:00 · `69aacd59f13be42314b14f57587ede8f6a83ca0d`

源码或验证入口 `tools/acceptance/v5-interaction-surfaces.py`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/69aacd59f13be42314b14f57587ede8f6a83ca0d)

## [control] Support focused AX root editors without window focus metadata

2026-10-16T08:54+08:00 · `1c167c9e7c3f0f3d6b96b468805ff22d5388fb36`

源码或验证入口 `tools/acceptance/v5-root-editor.py`、`backends/macos/Sources/Shared/NativeReceiverEvidence.swift`、`backends/macos/Sources/Shared/NativeReceiverSnapshot.swift`、`tests/fixtures/RootEditorProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1c167c9e7c3f0f3d6b96b468805ff22d5388fb36)

[同月目录](INDEX.md)
