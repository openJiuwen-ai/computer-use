---
topics: ["window-observation", "documentation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:8668bd71177450dc598de121944ed2e4520b4e79", "git:cua-programmatic-toolkit:54565f81f010e4c906793def1e2b8f2f2d7d3366", "git:cua-programmatic-toolkit:5878980f9eaad0ce2ca821873c337d61382df878", "git:cua-programmatic-toolkit:e691ac9793c98d242c37d83f818c32e3ff804311", "git:cua-programmatic-toolkit:895b97834dbaeea6f13f3ed39b5ff390eee1401c", "git:cua-programmatic-toolkit:343adf4330289d6944b75e4a0d3aba9d7ab97a2d", "git:cua-programmatic-toolkit:19f84e17b4f1c574a220e5ab537131cdad89075b"]
---

# 前身 · [read] Preserve distinct menu sources during bounded window discovery 等 7 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs/design`、`docs/archive`、`python`、`src/backends`、`docs/status`。

## [read] Preserve distinct menu sources during bounded window discovery

2026-10-12T13:45+08:00 · `8668bd71177450dc598de121944ed2e4520b4e79`

源码或验证入口 `python/tests/test_window_menus.py`、`python/src/computer_use/client/native.py`、`tools/acceptance/v5-linux-menu-sources.py`、`python/src/computer_use/observation/app.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8668bd71177450dc598de121944ed2e4520b4e79)

## [read] Document menu source discovery and partial observation evidence

2026-10-12T13:48+08:00 · `54565f81f010e4c906793def1e2b8f2f2d7d3366`

源码或验证入口 `docs/api/agent.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/54565f81f010e4c906793def1e2b8f2f2d7d3366)

## [control] Validate nested modal input against its live window ancestry

2026-10-12T15:29+08:00 · `5878980f9eaad0ce2ca821873c337d61382df878`

Use the same modal boundary for native objects, keyboard and application menus as for visual input. An explicitly selected child sheet remains operable inside its modal parent, while covering and ambiguous modal windows still block the original targe…
Verified with independent AppKit file-panel callbacks, the system file-panel view service, native tests and 1431 Python regressions. Keep fixed bindings and the existing pre-dispatch foreground policy.

源码或验证入口 `tools/acceptance/v5-nested-modal.py`、`src/backends/macos/Sources/Runtime/NativeExecution.swift`、`src/backends/macos/Tests/NativeWindowBoundaryTests.swift`、`docs/status/v5-implementation.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5878980f9eaad0ce2ca821873c337d61382df878)

## [control] Normalize AX action names without disabling independent input

2026-10-12T15:59+08:00 · `e691ac9793c98d242c37d83f818c32e3ff804311`

源码或验证入口 `tools/acceptance/v5-action-catalogue.py`、`src/backends/macos/Sources/Shared/NativeAction.swift`、`src/backends/macos/Sources/Runtime/NativeExecution.swift`、`src/backends/macos/Sources/Control/NativeElementControl.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e691ac9793c98d242c37d83f818c32e3ff804311)

## [read] Compact identical native property declarations without losing facts

2026-10-12T18:17+08:00 · `895b97834dbaeea6f13f3ed39b5ff390eee1401c`

源码或验证入口 `python/tests/test_fact_groups.py`、`tools/acceptance/v5-observation-baseline.py`、`python/src/computer_use/observation/fact_groups.py`、`python/src/computer_use/observation/native_facts.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/895b97834dbaeea6f13f3ed39b5ff390eee1401c)

## [read] [control] Align v5 documentation and record scoped acceptance

2026-10-12T19:29+08:00 · `343adf4330289d6944b75e4a0d3aba9d7ab97a2d`

源码或验证入口 `docs/api/protocol.d.ts`、`README.md`、`docs/README.md`、`docs/api/README.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/343adf4330289d6944b75e4a0d3aba9d7ab97a2d)

## [read] [control] Add black-box Agent acceptance guide

2026-10-12T19:31+08:00 · `19f84e17b4f1c574a220e5ab537131cdad89075b`

源码或验证入口 `docs/guides/README.md`、`docs/guides/black-box-e2e-testing.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/19f84e17b4f1c574a220e5ab537131cdad89075b)

[同月目录](INDEX.md)
