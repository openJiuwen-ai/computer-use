---
topics: ["target-binding", "window-observation", "architecture"]
sources: ["git:cua-programmatic-toolkit:805a07bf7b695e96e972a70841a458ef25572c99", "git:cua-programmatic-toolkit:49c773d865ecd80df73562dada583d12e84fc5f4", "git:cua-programmatic-toolkit:a14a1201c7b28257b73592d16280e5fa1e06241b", "git:cua-programmatic-toolkit:f4fd4025933a48ea9274ecbf118a62261a7681e9", "git:cua-programmatic-toolkit:7869350e23ec2db141962d769f64436a496f8ab3", "git:cua-programmatic-toolkit:d392d20b89bc5aa2062ccf9aaa6b64d1be90d105", "git:cua-programmatic-toolkit:c0341723784460f1cd64fd35876bda95f55fb29f"]
---

# [Linux] 前身 · [control] Resolve text receivers with deferred editing declarations 等 7 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`python`、`tests/fixtures`、`tools`、`docs/design`。

## [control] Resolve text receivers with deferred editing declarations

2026-10-11T01:01+08:00 · `805a07bf7b695e96e972a70841a458ef25572c99`

源码或验证入口 `python/tests/test_receiver_query.py`、`python/tests/test_selection_basis.py`、`tools/acceptance/v5-selected-text.py`、`python/tests/test_execution_engine.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/805a07bf7b695e96e972a70841a458ef25572c99)

## [control] Bind retained elements to declared logical cell positions

2026-10-11T01:24+08:00 · `49c773d865ecd80df73562dada583d12e84fc5f4`

源码或验证入口 `tools/acceptance/v5-logical-target.py`、`src/backends/macos/Sources/Shared/AXIdentity.swift`、`src/backends/macos/Sources/Shared/ElementIdentity.swift`、`src/backends/macos/Sources/Shared/ApplicationElements.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/49c773d865ecd80df73562dada583d12e84fc5f4)

## [control][read] clarify v5 receiver boundaries and current SDD baseline

2026-10-11T05:32+08:00 · `a14a1201c7b28257b73592d16280e5fa1e06241b`

源码或验证入口 `docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a14a1201c7b28257b73592d16280e5fa1e06241b)

## [control] document virtual receiver contract and verified v5 baseline

2026-10-11T05:51+08:00 · `f4fd4025933a48ea9274ecbf118a62261a7681e9`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f4fd4025933a48ea9274ecbf118a62261a7681e9)

## [control] require explicit receiver membership for v5 element input

2026-10-11T06:10+08:00 · `7869350e23ec2db141962d769f64436a496f8ab3`

Move focus containment decisions to bounded Python queries and bind their structural evidence to the native input contract. Preserve direct document boundaries, unique compound editors, and exact window input.
Validated 601 Python tests with five Swift probes and the macOS suite. The disposable receiver-boundary GUI acceptance is prepared but still pending desktop unlock; no actual UI success is claimed.

源码或验证入口 `python/tests/test_focus_member.py`、`python/tests/test_native_queries.py`、`python/tests/test_receiver_query.py`、`python/tests/test_native_transport.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7869350e23ec2db141962d769f64436a496f8ab3)

## [control] document explicit receiver boundaries and pending GUI acceptance

2026-10-11T06:11+08:00 · `d392d20b89bc5aa2062ccf9aaa6b64d1be90d105`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d392d20b89bc5aa2062ccf9aaa6b64d1be90d105)

## [control] add bound Linux v5 receiver preparation and key sequences

2026-10-11T10:18+08:00 · `c0341723784460f1cd64fd35876bda95f55fb29f`

源码或验证入口 `tools/acceptance/v5-linux-key.py`、`python/tests/test_linux_native_keyboard.py`、`python/src/computer_use/native_semantics.py`、`src/backends/linux/tests/v5_read_fixture.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/c0341723784460f1cd64fd35876bda95f55fb29f)

[同月目录](INDEX.md)
