---
topics: ["action-receipts", "window-observation", "verification", "input-routing"]
sources: ["git:cua-programmatic-toolkit:715f7679a0744e8f92fbb99ba6d416a6d55d9331", "git:cua-programmatic-toolkit:4ba5425e1bdcab9fa253304d28ca3be25c8d4895", "git:cua-programmatic-toolkit:7b17e3d5ecdbe6dfb76d27c4384a74ab570a22a9"]
---

# 前身 · [control] Restrict macOS sessions to the native v5 dispatcher 等 3 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/fixtures`、`docs/design`、`docs/status`、`python`。

## [control] Restrict macOS sessions to the native v5 dispatcher

2026-10-12T10:54+08:00 · `715f7679a0744e8f92fbb99ba6d416a6d55d9331`

源码或验证入口 `python/tests/test_linux_resources.py`、`tools/acceptance/v5-receiver-boundary.py`、`python/src/computer_use/scripts/native.py`、`src/backends/macos/Sources/Runtime/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/715f7679a0744e8f92fbb99ba6d416a6d55d9331)

## [read] Document macOS v5-only dispatch and verification limits

2026-10-12T10:57+08:00 · `4ba5425e1bdcab9fa253304d28ca3be25c8d4895`

源码或验证入口 `docs/design/read.md`、`docs/design/control.md`、`docs/status/support.md`、`docs/status/v5-implementation.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4ba5425e1bdcab9fa253304d28ca3be25c8d4895)

## [control] Prepare covered element windows before pointer dispatch

2026-10-12T17:34+08:00 · `7b17e3d5ecdbe6dfb76d27c4384a74ab570a22a9`

源码或验证入口 `tools/acceptance/v5-covered-element.py`、`src/backends/macos/Sources/Control/NativeElementPointerUnit.swift`、`tests/fixtures/CoveredElementProbe.swift`、`docs/status/known-issues.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7b17e3d5ecdbe6dfb76d27c4384a74ab570a22a9)

[同月目录](INDEX.md)
