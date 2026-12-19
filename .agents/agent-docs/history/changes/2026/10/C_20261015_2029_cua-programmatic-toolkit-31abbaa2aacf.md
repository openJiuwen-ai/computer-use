---
topics: ["input-routing", "agent-integration", "window-observation"]
sources: ["git:cua-programmatic-toolkit:31abbaa2aacfa1981537688a416acebf30434e63", "git:cua-programmatic-toolkit:fecf35fd9134d25fe5770866c0f68d542f24dade", "git:cua-programmatic-toolkit:f3e0c0b8fb05bbfccccb374a83c87601229d85a2"]
---

# 前身 · [control] Resolve native editors and add verified pointer preparation 等 3 项

2026-10-15 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`src/computer_use`、`tests`、`tests/fixtures`、`docs/status`。

## [control] Resolve native editors and add verified pointer preparation

2026-10-15T20:29+08:00 · `31abbaa2aacfa1981537688a416acebf30434e63`

Resolve hidden field editors from native focus/parent evidence and keep
independent child controls as boundaries. Use normal editing routes for

源码或验证入口 `src/computer_use/execution/query.py`、`src/computer_use/execution/engine.py`、`src/computer_use/execution/policy.py`、`src/computer_use/native_semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/31abbaa2aacfa1981537688a416acebf30434e63)

## [agent] Describe shared desktop pointer behavior accurately

2026-10-15T21:01+08:00 · `fecf35fd9134d25fe5770866c0f68d542f24dade`

源码或验证入口 `src/computer_use/react_demo/start.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fecf35fd9134d25fe5770866c0f68d542f24dade)

## [control] Route popover keyboard input through its containing window

2026-10-15T23:38+08:00 · `f3e0c0b8fb05bbfccccb374a83c87601229d85a2`

Resolve the native keyboard host separately from the selected interaction surface, and retain scope and receiver checks throughout preparation and dispatch.
Extend native and AppKit acceptance coverage for popover input, paste, out-of-scope focus and interrupted delivery. Document the fix, regression results and remaining Numbers acceptance failure.

源码或验证入口 `tools/acceptance/v5-interaction-surfaces.py`、`backends/macos/Sources/Shared/WindowGeometry.swift`、`backends/macos/Sources/Runtime/NativeExecution.swift`、`backends/macos/Sources/Control/NativeKeyboardUnit.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f3e0c0b8fb05bbfccccb374a83c87601229d85a2)

[同月目录](INDEX.md)
