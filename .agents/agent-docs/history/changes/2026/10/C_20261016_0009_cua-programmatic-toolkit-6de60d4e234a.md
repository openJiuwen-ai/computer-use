---
topics: ["window-observation", "verification"]
sources: ["git:cua-programmatic-toolkit:6de60d4e234a95f84055b84d3cdc557908e5d668", "git:cua-programmatic-toolkit:59b060f000e3cba5332641b08e1e65b3a6084f76", "git:cua-programmatic-toolkit:23c72a5a8f4c9375eaada0c5055956d70737e33e", "git:cua-programmatic-toolkit:315aa0f310664528bb4b0ef63cf80029e469f87a", "git:cua-programmatic-toolkit:d1fb7fe9b95a9b1eab1017c2e3c881d34a3da5d4", "git:cua-programmatic-toolkit:a2f1ed28bdc1bd95763d2cb0120ee78cd1c4168d", "git:cua-programmatic-toolkit:1ddae79250ca797020b0afac04f616eb030d7e2a"]
---

# 前身 · [control] Scope input discovery to confirmed modal descendants 等 7 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `skills`、`backends`、`docs/status`、`docs/design`、`tests`。

## [control] Scope input discovery to confirmed modal descendants

2026-10-16T00:09+08:00 · `6de60d4e234a95f84055b84d3cdc557908e5d668`

源码或验证入口 `tools/acceptance/v5-nested-modal.py`、`backends/macos/Sources/Runtime/NativeExecution.swift`、`backends/macos/Sources/Shared/NativeWindowBoundary.swift`、`backends/macos/Sources/Read/NativeApplicationReader.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6de60d4e234a95f84055b84d3cdc557908e5d668)

## [read] Preserve screenshot provenance through bytes conversion

2026-10-16T01:04+08:00 · `59b060f000e3cba5332641b08e1e65b3a6084f76`

Track explicit PNG bytes conversions by original capture identity while preserving freshness, delivery timing, and window bindings. Keep altered or unrelated copies untrusted and release conversion records with their source.
Add provenance, native client, and MCP runtime regression coverage.

源码或验证入口 `src/computer_use/protocol/png.py`、`src/computer_use/client/images.py`、`tests/test_runtime.py`、`tests/test_native_client.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/59b060f000e3cba5332641b08e1e65b3a6084f76)

## [read] Document image conversion provenance and lifetime

2026-10-16T01:25+08:00 · `23c72a5a8f4c9375eaada0c5055956d70737e33e`

Explain explicit bytes conversion of retained screenshots, image delivery timing, and the unchanged restrictions on independent copies. Correct the Python image type in the API reference and regenerate the three platform Skills.

源码或验证入口 `docs/api/agent.md`、`skills/computer-use/base.md`、`skills/computer-use-linux/SKILL.md`、`skills/computer-use-macos/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/23c72a5a8f4c9375eaada0c5055956d70737e33e)

## [control] Avoid enumerating hidden buffers during window validation

2026-10-16T01:44+08:00 · `315aa0f310664528bb4b0ef63cf80029e469f87a`

源码或验证入口 `backends/macos/Sources/Shared/NativeWindows.swift`、`docs/status/known-issues.md`、`docs/status/macos-ga-readiness.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/315aa0f310664528bb4b0ef63cf80029e469f87a)

## [read] Clarify modal following after explicit window selection

2026-10-16T02:36+08:00 · `d1fb7fe9b95a9b1eab1017c2e3c881d34a3da5d4`

源码或验证入口 `docs/api/agent.md`、`skills/computer-use/base.md`、`skills/computer-use-linux/SKILL.md`、`skills/computer-use-macos/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d1fb7fe9b95a9b1eab1017c2e3c881d34a3da5d4)

## [read] Document browser readonly capability evidence

2026-10-16T03:43+08:00 · `a2f1ed28bdc1bd95763d2cb0120ee78cd1c4168d`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a2f1ed28bdc1bd95763d2cb0120ee78cd1c4168d)

## [read] Bound wide accessibility relations and verify pagination

2026-10-16T04:25+08:00 · `1ddae79250ca797020b0afac04f616eb030d7e2a`

Limit implicit native relation batches to 128 targets so wide sibling collections leave room for descendant labels and actions. Preserve explicit page limits, native totals, cursors, and original operation references.
Add a 600-row AppKit acceptance fixture and SDK check, distinguishing native views from cells that share AXIdentifier. Update the read contract and acceptance guide.

源码或验证入口 `tools/acceptance/v5-wide-read.py`、`backends/macos/Sources/Read/NativeFactCollector.swift`、`tests/fixtures/WideReadProbe.swift`、`docs/guides/acceptance-tools.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1ddae79250ca797020b0afac04f616eb030d7e2a)

[同月目录](INDEX.md)
