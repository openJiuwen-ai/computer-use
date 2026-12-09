---
topics: ["window-observation", "architecture", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:fd935311dd850461f09a1bfe4accfc6461d02fde", "git:cua-programmatic-toolkit:266f19b8bd3f9c46023ea78ee22370268fc3fdb2", "git:cua-programmatic-toolkit:a89c5f5f55de15dbceb318aac7d236f3da6aa30a", "git:cua-programmatic-toolkit:0a54592fec332540a3143246f713100dc0f1dee0", "git:cua-programmatic-toolkit:38d5cd1c2d73bb266083cf9c47db4a76b26cc72b", "git:cua-programmatic-toolkit:4aa0c2ae05c4e7b4af671318c8bb23315217fcbe", "git:cua-programmatic-toolkit:12a340a7b28b27a5a2a60cb9baf91a69505d5eac"]
---

# 前身 · [read] Specify read scopes and document the independent capture pipeline 等 7 项

2026-10-10 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`docs/design`、`docs/proposals`、`docs/status`。

## [read] Specify read scopes and document the independent capture pipeline

2026-10-10T03:32+08:00 · `fd935311dd850461f09a1bfe4accfc6461d02fde`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/fd935311dd850461f09a1bfe4accfc6461d02fde)

## [read] Retain related native objects and support bounded relation continuation

2026-10-10T04:03+08:00 · `266f19b8bd3f9c46023ea78ee22370268fc3fdb2`

源码或验证入口 `python/tests/test_native_facts.py`、`python/tests/test_native_transport.py`、`python/src/computer_use/protocol/facts.py`、`python/src/computer_use/client/connection.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/266f19b8bd3f9c46023ea78ee22370268fc3fdb2)

## [control] Preserve target identities across incomplete native observations

2026-10-10T04:26+08:00 · `a89c5f5f55de15dbceb318aac7d236f3da6aa30a`

源码或验证入口 `src/backends/macos/Sources/Shared/AXIdentity.swift`、`src/backends/macos/Sources/Read/ApplicationReader.swift`、`src/backends/macos/Sources/Shared/ElementIdentity.swift`、`src/backends/macos/Sources/Shared/ObservedElements.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a89c5f5f55de15dbceb318aac7d236f3da6aa30a)

## [read] Document coordinated observations and remaining v5 boundaries

2026-10-10T08:22+08:00 · `0a54592fec332540a3143246f713100dc0f1dee0`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/0a54592fec332540a3143246f713100dc0f1dee0)

## [control] Coordinate first-read launch with a shared native call lifecycle

2026-10-10T09:55+08:00 · `38d5cd1c2d73bb266083cf9c47db4a76b26cc72b`

源码或验证入口 `python/tests/test_app_startup.py`、`python/tests/test_target_query.py`、`python/tests/test_read_lifecycle.py`、`python/tests/test_receiver_query.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/38d5cd1c2d73bb266083cf9c47db4a76b26cc72b)

## [control] Accept native editor parents that skip observed layout wrappers

2026-10-10T10:10+08:00 · `4aa0c2ae05c4e7b4af671318c8bb23315217fcbe`

源码或验证入口 `python/tests/test_receiver_query.py`、`python/src/computer_use/execution/receiver.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4aa0c2ae05c4e7b4af671318c8bb23315217fcbe)

## [read] Share native control semantics with execution for capability hints

2026-10-10T11:14+08:00 · `12a340a7b28b27a5a2a60cb9baf91a69505d5eac`

源码或验证入口 `python/tests/test_control_semantics.py`、`python/src/computer_use/scripts/check.py`、`python/src/computer_use/execution/graph.py`、`python/src/computer_use/execution/query.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/12a340a7b28b27a5a2a60cb9baf91a69505d5eac)

[同月目录](INDEX.md)
