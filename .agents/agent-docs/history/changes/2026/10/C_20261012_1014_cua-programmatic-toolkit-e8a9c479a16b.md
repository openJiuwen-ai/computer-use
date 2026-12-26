---
topics: ["input-routing", "window-observation", "verification", "architecture", "foreground"]
sources: ["git:cua-programmatic-toolkit:e8a9c479a16b4b193775b944ca7fbedd62ba484e", "git:cua-programmatic-toolkit:cd8b87ecb6b918ab52d0900bfbad89611fa1e0b5", "git:cua-programmatic-toolkit:313866ccf1e94e662dd57f761029855bc939d22c", "git:cua-programmatic-toolkit:e75fa50340bc23761eb44fd6687cc7a1a5fe28df", "git:cua-programmatic-toolkit:36d7e316ee5c2874c3e2a6c1eba803714f645f6d", "git:cua-programmatic-toolkit:576b700465de4356c545ebe48f825258a1ce4404"]
---

# [Windows] 前身 · [read] Document Windows captured-window pointer contracts and verification 等 6 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs/status`、`skills`、`docs/design`、`src/backends`、`python`。

## [read] Document Windows captured-window pointer contracts and verification

2026-10-12T10:14+08:00 · `e8a9c479a16b4b193775b944ca7fbedd62ba484e`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e8a9c479a16b4b193775b944ca7fbedd62ba484e)

## [control] Reconcile App keyboard context after observed modal closes

2026-10-12T14:21+08:00 · `cd8b87ecb6b918ab52d0900bfbad89611fa1e0b5`

源码或验证入口 `python/src/computer_use/client/native.py`、`python/tests/test_app_keyboard_context.py`、`tools/acceptance/v5-linux-modal-keyboard.py`、`python/src/computer_use/client/window_context.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cd8b87ecb6b918ab52d0900bfbad89611fa1e0b5)

## [control] Document modal keyboard recovery and real Calc acceptance

2026-10-12T14:25+08:00 · `313866ccf1e94e662dd57f761029855bc939d22c`

源码或验证入口 `docs/api/agent.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/313866ccf1e94e662dd57f761029855bc939d22c)

## [control] Document global-pointer compatibility evidence and remaining limits

2026-10-12T16:03+08:00 · `e75fa50340bc23761eb44fd6687cc7a1a5fe28df`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e75fa50340bc23761eb44fd6687cc7a1a5fe28df)

## [control] Route already-foreground pointer input through the bound window

2026-10-12T16:29+08:00 · `36d7e316ee5c2874c3e2a6c1eba803714f645f6d`

源码或验证入口 `tools/acceptance/v5-native-pointer.py`、`tools/acceptance/v5-pointer-location.py`、`src/backends/macos/Sources/Runtime/NativeExecution.swift`、`src/backends/macos/Sources/Control/NativePointerUnit.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/36d7e316ee5c2874c3e2a6c1eba803714f645f6d)

## [control] Record foreground pointer acceptance and remaining limits

2026-10-12T16:31+08:00 · `576b700465de4356c545ebe48f825258a1ce4404`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/576b700465de4356c545ebe48f825258a1ce4404)

[同月目录](INDEX.md)
