---
topics: ["input-routing", "foreground", "window-observation"]
sources: ["git:cua-programmatic-toolkit:d5272013223b0ca0d5fe5a7b7fdabfce1adb5ba8", "git:cua-programmatic-toolkit:83f0c5b9267a6689a0153b0620458f0060ef294b", "git:cua-programmatic-toolkit:f8bb975322fab8fdd7a8b662f3ded80855d76a69", "git:cua-programmatic-toolkit:45c0703ef655a23ce9aacd390576c96425c50f34", "git:cua-programmatic-toolkit:684f37e34ed5c4c3f19e4304fd5c73da75b5bc1f", "git:cua-programmatic-toolkit:5b8606eee4a2dc47da56c3a22cb932305f91eee0", "git:cua-programmatic-toolkit:1d4806be212e2e1e803888ba47c4a46f0d54f588"]
---

# 前身 · [control] Prefer background keyboard preparation for contextual text edits 等 7 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`docs/status`、`tests`、`tools`、`docs/design`。

## [control] Prefer background keyboard preparation for contextual text edits

2026-10-16T00:31+08:00 · `d5272013223b0ca0d5fe5a7b7fdabfce1adb5ba8`

Before a contextual text setter mutates an editor, try its explicitly
available background keyboard preparation once. Reinspect the receiver

源码或验证入口 `src/computer_use/execution/policy.py`、`tools/acceptance/v5-selected-text.py`、`tests/test_execution_engine.py`、`tests/fixtures/SecondaryActionProbe.swift`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d5272013223b0ca0d5fe5a7b7fdabfce1adb5ba8)

## [control] Omit redundant pointer preparation for ready editors

2026-10-16T00:43+08:00 · `83f0c5b9267a6689a0153b0620458f0060ef294b`

Keep explicit focus and genuinely unready pointer preparation. The unavailable-editor, explicit-paste and focus-scope desktop regressions pass.

源码或验证入口 `tools/acceptance/v5-selected-text.py`、`backends/macos/Sources/Runtime/NativeExecution.swift`、`docs/guides/acceptance-tools.md`、`docs/status/macos-ga-readiness.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/83f0c5b9267a6689a0153b0620458f0060ef294b)

## [control] Count preflight checks toward keyboard pacing

2026-10-16T03:32+08:00 · `f8bb975322fab8fdd7a8b662f3ded80855d76a69`

Include validation work in the existing inter-character interval and revalidate after every remaining wait. Preserve receiver, process, window and dispatch checks without changing input routes or deadlines.
Add pacing mechanism tests and configurable long-text acceptance; record native and browser validation evidence and outstanding limitations.

源码或验证入口 `tools/acceptance/v5-selected-text.py`、`backends/macos/Sources/Control/Input.swift`、`backends/macos/Sources/Control/InputPacing.swift`、`tests/run_macos.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f8bb975322fab8fdd7a8b662f3ded80855d76a69)

## [control] Refresh ready foreground menus without title clicks

2026-10-16T05:19+08:00 · `45c0703ef655a23ce9aacd390576c96425c50f34`

源码或验证入口 `tools/acceptance/v5-menu-title.py`、`backends/macos/Sources/Control/NativeMenuUnit.swift`、`tests/fixtures/InactiveMenuProbe.swift`、`docs/guides/acceptance-tools.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/45c0703ef655a23ce9aacd390576c96425c50f34)

## [control] Support punctuation shortcuts across keyboard backends

2026-10-16T09:16+08:00 · `684f37e34ed5c4c3f19e4304fd5c73da75b5bc1f`

源码或验证入口 `tools/acceptance/v5-key-chords.py`、`backends/windows/NativeKeyboard.cs`、`src/computer_use/protocol/validation.py`、`backends/macos/Sources/Control/Input.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/684f37e34ed5c4c3f19e4304fd5c73da75b5bc1f)

## [control] Record Impress pointer and native-selection comparisons

2026-10-16T11:04+08:00 · `5b8606eee4a2dc47da56c3a22cb932305f91eee0`

源码或验证入口 `docs/status/known-issues.md`、`docs/archive/acceptance/2026-10/control/impress-alignment-20261016.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5b8606eee4a2dc47da56c3a22cb932305f91eee0)

## [control] Document WPS name-box focus and input route comparisons

2026-10-16T12:14+08:00 · `1d4806be212e2e1e803888ba47c4a46f0d54f588`

源码或验证入口 `docs/status/known-issues.md`、`docs/archive/acceptance/2026-10/control/wps-modal-stack-20261016.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1d4806be212e2e1e803888ba47c4a46f0d54f588)

[同月目录](INDEX.md)
