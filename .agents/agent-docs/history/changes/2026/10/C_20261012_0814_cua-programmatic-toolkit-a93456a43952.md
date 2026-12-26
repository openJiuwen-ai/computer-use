---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:a93456a439527d10c402cc12c2d6d5712ff1bec9", "git:cua-programmatic-toolkit:0d9db3e0b9fbb64c9f1e412bff9cc7f6fb24c163", "git:cua-programmatic-toolkit:a0a3ab06ed9104c3154122ac17a70d701c685b1f", "git:cua-programmatic-toolkit:75956fedb36b14c5469bbf06e59b462bff630ef4", "git:cua-programmatic-toolkit:26daead45866e2f46167e501c0730223c1cc1297", "git:cua-programmatic-toolkit:4be035533a9264876e9f783a04ed4a143811eaf8", "git:cua-programmatic-toolkit:cf0a7d93db8a94a116c5c53b29522e74293150f7"]
---

# 前身 · [control] Default Python sessions and setup to native protocol 5 等 7 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/fixtures`、`python`、`tools`、`docs/status`。

## [control] Default Python sessions and setup to native protocol 5

2026-10-12T08:14+08:00 · `a93456a439527d10c402cc12c2d6d5712ff1bec9`

源码或验证入口 `tools/acceptance/v5-public-api.py`、`python/tests/test_native_client.py`、`tools/acceptance/v5-linux-tables.py`、`python/tests/test_linux_resources.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a93456a439527d10c402cc12c2d6d5712ff1bec9)

## [control] Retire Linux legacy execution from the production driver

2026-10-12T10:37+08:00 · `0d9db3e0b9fbb64c9f1e412bff9cc7f6fb24c163`

源码或验证入口 `setup.py`、`python/tests/test_linux_native.py`、`python/tests/test_linux_resources.py`、`src/backends/linux/tests/test_runtime.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/0d9db3e0b9fbb64c9f1e412bff9cc7f6fb24c163)

## [control] Separate macOS native helpers from legacy strategy

2026-10-12T11:16+08:00 · `a0a3ab06ed9104c3154122ac17a70d701c685b1f`

Archive the unused tree renderer, editor lookup, input routing and session observation cache. Extract window discovery, immutable text paging, provider identity and addressed input guards unchanged into v5 native helpers; remove unread menu caches.
Validated with the macOS native suite, 1379 Python tests, resource-manifest checks and public Computer background input acceptance including receiver drift.

源码或验证入口 `src/backends/macos/Sources/Runtime/Driver.swift`、`src/backends/macos/Sources/Read/ElementLookup.swift`、`src/backends/macos/Sources/Control/ElementMenu.swift`、`src/backends/macos/Sources/Control/ElementText.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a0a3ab06ed9104c3154122ac17a70d701c685b1f)

## [control] Record reproduced AT-SPI transient object lifetime limitation

2026-10-12T14:38+08:00 · `75956fedb36b14c5469bbf06e59b462bff630ef4`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/75956fedb36b14c5469bbf06e59b462bff630ef4)

## [control] Record Writer acceptance results and unresolved input effects

2026-10-12T15:38+08:00 · `26daead45866e2f46167e501c0730223c1cc1297`

Separate the verified nested-modal repair from the incomplete OSWorld task. Preserve evidence for duplicate action declarations, unresolved paragraph receiver preparation and a dispatched pointer click with no observed selection change.

源码或验证入口 `docs/status/known-issues.md`、`docs/status/v5-implementation.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/26daead45866e2f46167e501c0730223c1cc1297)

## [control] Preserve actionable recovery guidance before any effects

2026-10-12T16:53+08:00 · `4be035533a9264876e9f783a04ed4a143811eaf8`

源码或验证入口 `python/tests/test_execution_engine.py`、`python/src/computer_use/execution/engine.py`、`python/src/computer_use/execution/policy.py`、`docs/api/agent.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4be035533a9264876e9f783a04ed4a143811eaf8)

## [control] Retire unused macOS input strategies from production

2026-10-12T17:52+08:00 · `cf0a7d93db8a94a116c5c53b29522e74293150f7`

Keep route selection in the Python engine and the input barrier in NativeOperation. Archive the unused v3 pointer, desktop, virtual-focus and read-retry orchestration; retain native identity, event encoding, window preparation and cleanup mechanisms.
Validate with the complete native suite, 1434 frozen Python tests, live receiver/menu/covered-window chains and a wheel resource audit with stale-build canaries.

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Control/DesktopInput.swift`、`src/backends/macos/Sources/Control/PointerInput.swift`、`src/backends/macos/Sources/Control/BackgroundTarget.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cf0a7d93db8a94a116c5c53b29522e74293150f7)

[同月目录](INDEX.md)
