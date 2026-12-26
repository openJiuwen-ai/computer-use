---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:d2e4eaf499e30cea8526c448b9f0cbbfb9390fc3", "git:cua-programmatic-toolkit:2dc8bf9da727a59a4aa33010dd4bfed44a60e187", "git:cua-programmatic-toolkit:48256ae23403ff951b34655c47e8d354e53c2292", "git:cua-programmatic-toolkit:474e3bce088058ea8cb08b880a8d77697aca739a", "git:cua-programmatic-toolkit:561f94fef71f517d43e0e269246d35d8be0a8df2", "git:cua-programmatic-toolkit:6c7cf9eac56b52518ad2a3a26b95d883fc02deb4", "git:cua-programmatic-toolkit:ea3ac94ca9c461ec80130aaf5d5b6c15ad8e143b"]
---

# 前身 · [control] Add v5 execution engine and leased native action units 等 7 项

2026-10-10 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`tests/fixtures`、`skills`、`docs/design`。

## [control] Add v5 execution engine and leased native action units

2026-10-10T01:24+08:00 · `d2e4eaf499e30cea8526c448b9f0cbbfb9390fc3`

Use ordinary Python coroutines and add an explicit protocol-v4 NativePort. Keep operation identity, deadlines, step deduplication, dispatch barriers and cleanup separate from RPC lifetime.

源码或验证入口 `python/tests/test_runtime.py`、`python/tests/test_async_api.py`、`python/tests/test_connection.py`、`python/tests/test_tool_hosts.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d2e4eaf499e30cea8526c448b9f0cbbfb9390fc3)

## [control] Resolve scoped element paths within native operations

2026-10-10T05:17+08:00 · `2dc8bf9da727a59a4aa33010dd4bfed44a60e187`

源码或验证入口 `python/tests/test_target_query.py`、`python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py`、`python/src/computer_use/execution/query.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/2dc8bf9da727a59a4aa33010dd4bfed44a60e187)

## [control] Align inspection requests with the native decoder

2026-10-10T06:05+08:00 · `48256ae23403ff951b34655c47e8d354e53c2292`

源码或验证入口 `python/tests/test_native_queries.py`、`python/tests/test_native_transport.py`、`python/src/computer_use/client/connection.py`、`python/src/computer_use/protocol/execution.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/48256ae23403ff951b34655c47e8d354e53c2292)

## [control] Clarify v5 actuator ownership and reproducible execution SDD

2026-10-10T06:33+08:00 · `474e3bce088058ea8cb08b880a8d77697aca739a`

源码或验证入口 `docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/474e3bce088058ea8cb08b880a8d77697aca739a)

## [control] Resolve contained editors in Python and guard native actuators

2026-10-10T06:49+08:00 · `561f94fef71f517d43e0e269246d35d8be0a8df2`

源码或验证入口 `python/tests/test_native_facts.py`、`python/tests/test_native_queries.py`、`python/tests/test_receiver_query.py`、`python/tests/test_native_transport.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/561f94fef71f517d43e0e269246d35d8be0a8df2)

## [control] Specify v5 responsibilities and document replacement execution

2026-10-10T07:53+08:00 · `6c7cf9eac56b52518ad2a3a26b95d883fc02deb4`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6c7cf9eac56b52518ad2a3a26b95d883fc02deb4)

## [control] Document installation launch and update v5 execution baseline

2026-10-10T09:03+08:00 · `ea3ac94ca9c461ec80130aaf5d5b6c15ad8e143b`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ea3ac94ca9c461ec80130aaf5d5b6c15ad8e143b)

[同月目录](INDEX.md)
