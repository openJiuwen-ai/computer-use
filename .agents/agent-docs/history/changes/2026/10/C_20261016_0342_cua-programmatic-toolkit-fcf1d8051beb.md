---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:fcf1d8051beb6e092ac417505e6da2110eba289f", "git:cua-programmatic-toolkit:cf7f3914bdde1a6a53d4131b797233bf8ae0b2fc", "git:cua-programmatic-toolkit:6d8b326f40f4beef948484b7b52e9ec7186e7965", "git:cua-programmatic-toolkit:cd8bce0841ffc4b35f8fbc0f801789f59da2d98e", "git:cua-programmatic-toolkit:7320ad9805464f3a56eb71eebf4e15b24d54441c", "git:cua-programmatic-toolkit:3ebc1be07ee511b0af96c7cdb9b182fddb33d356", "git:cua-programmatic-toolkit:28f8043880925f1c474a7b310c2711d94d49a1a0"]
---

# [macOS] 前身 · [control] Verify the complete 1500-character input chain 等 7 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs/status`、`docs/archive`、`tools`、`backends`、`docs/design`。

## [control] Verify the complete 1500-character input chain

2026-10-16T03:42+08:00 · `fcf1d8051beb6e092ac417505e6da2110eba289f`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fcf1d8051beb6e092ac417505e6da2110eba289f)

## [control] Validate save-panel input and document visual recovery

2026-10-16T06:32+08:00 · `cf7f3914bdde1a6a53d4131b797233bf8ae0b2fc`

源码或验证入口 `tools/acceptance/v5-nested-modal.py`、`tests/fixtures/FilePanelProbe.swift`、`docs/status/known-issues.md`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cf7f3914bdde1a6a53d4131b797233bf8ae0b2fc)

## [control] Record GIMP and Inkscape task outcomes and recovery traces

2026-10-16T07:20+08:00 · `6d8b326f40f4beef948484b7b52e9ec7186e7965`

源码或验证入口 `docs/status/macos-ga-readiness.zh-CN.md`、`docs/archive/acceptance/2026-10/README.md`、`docs/archive/acceptance/2026-10/control/graphics-tasks-20261016.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6d8b326f40f4beef948484b7b52e9ec7186e7965)

## [control] Add native host cancellation acceptance probe

2026-10-16T08:00+08:00 · `cd8bce0841ffc4b35f8fbc0f801789f59da2d98e`

Exercise partial input cancellation, stale App handles, explicit fresh-session recovery, and desktop stability with a disposable AppKit fixture. Live acceptance remains pending: the initial run required a forced driver exit.

源码或验证入口 `tools/acceptance/v5-host-cancel.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cd8bce0841ffc4b35f8fbc0f801789f59da2d98e)

## [control] Record macOS acceptance results and open limitations

2026-10-16T08:00+08:00 · `7320ad9805464f3a56eb71eebf4e15b24d54441c`

Record the successful Inkscape task rerun and paired whitespace diagnosis, including the CUA comparison. Preserve the native cancellation limitation and incomplete recovery validation in known issues.

源码或验证入口 `docs/status/known-issues.md`、`docs/status/macos-ga-readiness.zh-CN.md`、`docs/archive/acceptance/2026-10/control/graphics-tasks-20261016.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7320ad9805464f3a56eb71eebf4e15b24d54441c)

## [control] Allow queued cancellation between text input events

2026-10-16T08:18+08:00 · `3ebc1be07ee511b0af96c7cdb9b182fddb33d356`

Service the main queue between characters even when synchronous preflight consumes the pacing interval, then revalidate before dispatch. Preserve event routing, pairing, deadlines, and no-replay behavior.

源码或验证入口 `tools/acceptance/v5-host-cancel.py`、`backends/macos/Sources/Control/InputPacing.swift`、`backends/macos/Tests/InputPacingTests.swift`、`docs/status/known-issues.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3ebc1be07ee511b0af96c7cdb9b182fddb33d356)

## [control] Add isolated Finder file workflow acceptance task

2026-10-16T08:29+08:00 · `28f8043880925f1c474a7b310c2711d94d49a1a0`

源码或验证入口 `tools/acceptance/react-finder-files.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/28f8043880925f1c474a7b310c2711d94d49a1a0)

[同月目录](INDEX.md)
