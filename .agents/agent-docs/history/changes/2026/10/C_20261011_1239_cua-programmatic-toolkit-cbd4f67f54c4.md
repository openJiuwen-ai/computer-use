---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:cbd4f67f54c4b2111de3cd5f5787f122db8688b7", "git:cua-programmatic-toolkit:fbb1e83dee15de51332b1317e787733c48e37e81", "git:cua-programmatic-toolkit:81d630c5c51e0cdb595ed6254779e6793eed0e73", "git:cua-programmatic-toolkit:732f5f6d165cb0f63bdb039e20fcdb5ee2b88597", "git:cua-programmatic-toolkit:34a55d310b80a6abf0858991cf6e409ad192956d", "git:cua-programmatic-toolkit:9f0e6983a565f0dc2b50522580391b9ba175f855", "git:cua-programmatic-toolkit:96d2a234abba7fdba8a03dd47ed2036ef83cb85e"]
---

# [Linux] 前身 · [control] revalidate Linux target scope after provider callbacks 等 7 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`tools`、`docs/status`、`docs/design`。

## [control] revalidate Linux target scope after provider callbacks

2026-10-11T12:39+08:00 · `cbd4f67f54c4b2111de3cd5f5787f122db8688b7`

源码或验证入口 `tools/acceptance/v5-linux-text.py`、`python/tests/test_linux_native_target_boundary.py`、`src/backends/linux/src/computer_use_linux/native_text.py`、`src/backends/linux/src/computer_use_linux/native_action.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cbd4f67f54c4b2111de3cd5f5787f122db8688b7)

## [control] document Linux callback boundary checks and acceptance

2026-10-11T12:42+08:00 · `fbb1e83dee15de51332b1317e787733c48e37e81`

源码或验证入口 `docs/status/linux-backend.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fbb1e83dee15de51332b1317e787733c48e37e81)

## [control] bind Linux internal editors to operation-scoped native evidence

2026-10-11T13:56+08:00 · `81d630c5c51e0cdb595ed6254779e6793eed0e73`

源码或验证入口 `tools/acceptance/v5-linux-receiver.py`、`python/tests/test_linux_native_receiver.py`、`python/tests/test_linux_native_selection.py`、`src/backends/linux/tests/v5_receiver_fixture.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/81d630c5c51e0cdb595ed6254779e6793eed0e73)

## [control] Support Linux composite editors and XKB text input

2026-10-11T19:49+08:00 · `732f5f6d165cb0f63bdb039e20fcdb5ee2b88597`

Resolve declared composite controls to their unique editor in the shared
Python layer, preserving owner scope and explicit read-only constraints.

源码或验证入口 `python/tests/test_linux_x11_text.py`、`tools/acceptance/v5-linux-receiver.py`、`tools/acceptance/v5-linux-typed-text.py`、`python/src/computer_use/scripts/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/732f5f6d165cb0f63bdb039e20fcdb5ee2b88597)

## [control] Decouple Linux native setup from legacy Orca resources

2026-10-11T21:29+08:00 · `34a55d310b80a6abf0858991cf6e409ad192956d`

源码或验证入口 `python/tests/test_linux_resources.py`、`tools/acceptance/v5-linux-environment.py`、`python/src/computer_use/scripts/native.py`、`src/backends/linux/src/computer_use_linux/__main__.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/34a55d310b80a6abf0858991cf6e409ad192956d)

## [control] Document Linux control parts and native environment acceptance

2026-10-11T21:32+08:00 · `9f0e6983a565f0dc2b50522580391b9ba175f855`

源码或验证入口 `docs/guides/linux.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/9f0e6983a565f0dc2b50522580391b9ba175f855)

## [control] Decouple host handles and check sessions from legacy controllers

2026-10-11T23:50+08:00 · `96d2a234abba7fdba8a03dd47ed2036ef83cb85e`

源码或验证入口 `python/tests/test_runtime.py`、`python/src/computer_use/client/host.py`、`python/src/computer_use/mcp/runtime.py`、`python/src/computer_use/client/handles.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/96d2a234abba7fdba8a03dd47ed2036ef83cb85e)

[同月目录](INDEX.md)
