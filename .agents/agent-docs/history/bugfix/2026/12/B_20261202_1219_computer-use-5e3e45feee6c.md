---
topics: ["target-binding", "input-routing", "window-observation"]
sources: ["git:computer-use:5e3e45feee6cafad20253b8ab9c202909b989365", "git:computer-use:58097293cc3f45493c36ddf986537ef5a02f1f1f"]
---

# [macOS] SDK · fix(macos): preserve clicks on retained standalone cell captions 等 2 项

2026-12-02 的个人仓分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `os_adapter/macos`、`tests/manual`。

## fix(macos): preserve clicks on retained standalone cell captions

2026-12-02T12:19+08:00 · `5e3e45feee6cafad20253b8ab9c202909b989365`

源码或验证入口 `os_adapter/macos/Sources/Control/NativeElementPointerUnit.swift`、`os_adapter/macos/Sources/Control/NativeElementHitSelection.swift`、`os_adapter/macos/Tests/NativeCellContentHitTests.swift`。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/5e3e45feee6cafad20253b8ab9c202909b989365)

## fix(macos): preserve input receivers through window and editor transitions

2026-12-02T16:47+08:00 · `58097293cc3f45493c36ddf986537ef5a02f1f1f`

Keep a directed press on its captured window across overlapping surfaces and key-window changes. Retain prepared keyboard focus through dispatch and verify menu membership and cell editor ownership against their original bindings.
Verified with 34 Swift tests, nine GUI regressions and real GIMP and Calc runs.

源码或验证入口 `os_adapter/macos/Sources/Read/NativeDirectory.swift`、`os_adapter/macos/Sources/Control/NativeMenuUnit.swift`、`os_adapter/macos/Sources/Runtime/NativeOperation.swift`、`os_adapter/macos/Sources/Contracts/NativeInputUnit.swift` 等。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/58097293cc3f45493c36ddf986537ef5a02f1f1f)

[同月目录](INDEX.md)
