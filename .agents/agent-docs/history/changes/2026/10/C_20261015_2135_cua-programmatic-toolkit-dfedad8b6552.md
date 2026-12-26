---
topics: ["foreground", "window-observation"]
sources: ["git:cua-programmatic-toolkit:dfedad8b65525f2d7660f38b7d885ec45f1959e2", "git:cua-programmatic-toolkit:5c7865501b65d17d4f20816d4eaf8f4706e583bb", "git:cua-programmatic-toolkit:a4934f2e1dc30e6a7a386c35d3b2039b8a8cefe8"]
---

# 前身 · [control] Validate editors beneath reported focus containers 等 3 项

2026-10-15 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`docs/status`、`src/computer_use`、`tests/fixtures`、`docs/design`。

## [control] Validate editors beneath reported focus containers

2026-10-15T21:35+08:00 · `dfedad8b65525f2d7660f38b7d885ec45f1959e2`

Preserve coarse native focus reports and let Python select a bounded, same-window ancestor relationship for the explicitly addressed editor.
Add protocol, query and native regression coverage, a monitored AppKit acceptance fixture, and design and acceptance documentation.

源码或验证入口 `tools/acceptance/v5-focus-scope.py`、`src/computer_use/execution/engine.py`、`src/computer_use/execution/native.py`、`src/computer_use/protocol/execution.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/dfedad8b65525f2d7660f38b7d885ec45f1959e2)

## [control] Separate window routing from incomplete AX focus ownership

2026-10-15T22:00+08:00 · `5c7865501b65d17d4f20816d4eaf8f4706e583bb`

Keep input to an explicitly confirmed key window available when control-focus ownership is unknown. Only confirmed same-window focus objects can authorize Element input; known cross-window conflicts and receiver continuity guards remain enforced.
Reproduce the refusal with an AppKit provider and verify window input, addressed-input refusal, and partial stop on a key-window handoff.

源码或验证入口 `tools/acceptance/v5-focus-scope.py`、`backends/macos/Sources/Shared/NativeReceiverEvidence.swift`、`backends/macos/Sources/Shared/NativeReceiverSnapshot.swift`、`tests/fixtures/FocusScopeProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5c7865501b65d17d4f20816d4eaf8f4706e583bb)

## [control] Use local focus when the application focus report is absent

2026-10-15T22:24+08:00 · `a4934f2e1dc30e6a7a386c35d3b2039b8a8cefe8`

源码或验证入口 `tools/acceptance/v5-focus-scope.py`、`backends/macos/Sources/Control/NativeKeyboardUnit.swift`、`backends/macos/Sources/Shared/NativeReceiverEvidence.swift`、`backends/macos/Sources/Shared/NativeReceiverSnapshot.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a4934f2e1dc30e6a7a386c35d3b2039b8a8cefe8)

[同月目录](INDEX.md)
