---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:4182954862c5889c9405633dc8aef0bf6f7c02d7", "git:cua-programmatic-toolkit:b482ccaf4fef3a85a5652f73514d4851607e0352", "git:cua-programmatic-toolkit:caef735b5127dfab53964989325ffe14747606ab", "git:cua-programmatic-toolkit:f632ff7c9c48766bd1914f58160f858495f6d7a1", "git:cua-programmatic-toolkit:e0fe0d31e30480c1ac07fcbb1ef09eb7c90fcdcc", "git:cua-programmatic-toolkit:f94d22d46cf7d4934ebdd349dd285c0836bb1952", "git:cua-programmatic-toolkit:fb50019bf206ebd15eac1a386d554250a71bd3f8"]
---

# [Linux] 前身 · [control] Prepare cold native editors before choosing text input 等 7 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`python`、`tools`、`tests/fixtures`、`docs/design`。

## [control] Prepare cold native editors before choosing text input

2026-10-11T00:20+08:00 · `4182954862c5889c9405633dc8aef0bf6f7c02d7`

源码或验证入口 `tools/acceptance/v5-selected-text.py`、`python/tests/test_execution_engine.py`、`python/src/computer_use/protocol/execution.py`、`src/backends/macos/Sources/Runtime/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4182954862c5889c9405633dc8aef0bf6f7c02d7)

## [control] Document native editor preparation and acceptance boundaries

2026-10-11T00:22+08:00 · `b482ccaf4fef3a85a5652f73514d4851607e0352`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b482ccaf4fef3a85a5652f73514d4851607e0352)

## [control] Document logical target lifetime and verified input boundaries

2026-10-11T01:26+08:00 · `caef735b5127dfab53964989325ffe14747606ab`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/caef735b5127dfab53964989325ffe14747606ab)

## [control] resolve contained editors through live parent evidence

2026-10-11T03:00+08:00 · `f632ff7c9c48766bd1914f58160f858495f6d7a1`

Use the focused editor only as a candidate, prove its parent path within the requested control, and preserve the structural selection basis for native dispatch checks.
Refresh primitive catalogues per selection so owner inspection does not erase a prepared editor contract. Cover real shared-editor insertion, replacement, paste, command keys, owner changes, and background effects.

源码或验证入口 `python/tests/test_receiver_query.py`、`python/tests/test_native_transport.py`、`tools/acceptance/v5-reverse-editor.py`、`python/tests/test_control_semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f632ff7c9c48766bd1914f58160f858495f6d7a1)

## [control] consolidate v5 ownership rules and current execution SDD

2026-10-11T06:34+08:00 · `e0fe0d31e30480c1ac07fcbb1ef09eb7c90fcdcc`

源码或验证入口 `docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e0fe0d31e30480c1ac07fcbb1ef09eb7c90fcdcc)

## [control] add bound Linux native text execution

2026-10-11T07:40+08:00 · `f94d22d46cf7d4934ebdd349dd285c0836bb1952`

源码或验证入口 `python/tests/test_linux_native.py`、`tools/acceptance/v5-linux-text.py`、`python/tests/test_linux_native_text.py`、`src/backends/linux/tests/test_runtime.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f94d22d46cf7d4934ebdd349dd285c0836bb1952)

## [control] add bound Linux native actions and shared control semantics

2026-10-11T08:05+08:00 · `fb50019bf206ebd15eac1a386d554250a71bd3f8`

源码或验证入口 `python/tests/test_linux_native.py`、`tools/acceptance/v5-linux-text.py`、`python/tests/test_linux_native_action.py`、`python/src/computer_use/native_semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fb50019bf206ebd15eac1a386d554250a71bd3f8)

[同月目录](INDEX.md)
