---
topics: ["window-observation", "architecture"]
sources: ["git:cua-programmatic-toolkit:1cd2bce77214ae4734f7eb872ea76d29deca7638", "git:cua-programmatic-toolkit:d13c4870a2e8a3d2c707babbada0f9e29b0a6801", "git:cua-programmatic-toolkit:e583bf66803ee7d43faf882723cf0c1fd54ed492", "git:cua-programmatic-toolkit:631b7e466cc5a6474b6b47d3c5d12befb047080a", "git:cua-programmatic-toolkit:f0cb7c54b11bf6602496e1113ca6545de72c0b3e", "git:cua-programmatic-toolkit:612fc73412ee637bbadc0975bfc75dbdc2bdb699", "git:cua-programmatic-toolkit:bf8dd2e100d127163a034603294bb92c30ce7441"]
---

# [Windows] 前身 · [read] Move control composition to Python and preserve native actions 等 7 项

2026-10-10 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`tests/fixtures`、`docs/design`、`docs/proposals`。

## [read] Move control composition to Python and preserve native actions

2026-10-10T01:24+08:00 · `1cd2bce77214ae4734f7eb872ea76d29deca7638`

源码或验证入口 `src/protocol/tree.ts`、`src/protocol/observation.ts`、`src/observation/projection.ts`、`python/tests/test_semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1cd2bce77214ae4734f7eb872ea76d29deca7638)

## [control] Document v5 execution design and current read/write SDD

2026-10-10T01:25+08:00 · `d13c4870a2e8a3d2c707babbada0f9e29b0a6801`

Separate the target Python/native pipeline from the reproducible as-built implementation. Record contracts, ownership, platform gaps, migration stages and verification evidence, including the uncompleted desktop acceptance.

源码或验证入口 `docs/README.md`、`docs/api/protocol.md`、`docs/design/README.md`、`docs/proposals/README.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d13c4870a2e8a3d2c707babbada0f9e29b0a6801)

## [control] Retain native targets and recheck live window scope

2026-10-10T02:25+08:00 · `e583bf66803ee7d43faf882723cf0c1fd54ed492`

Pin operation targets and observation aliases against local cache eviction. Recheck actual window membership immediately before the dispatch barrier; retained object identity alone does not prove its current input scope.

源码或验证入口 `src/backends/macos/Sources/Read/ApplicationReader.swift`、`src/backends/macos/Sources/Runtime/NativeExecution.swift`、`src/backends/macos/Sources/Shared/ObservedElements.swift`、`src/backends/macos/Sources/Control/NativeActionUnit.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e583bf66803ee7d43faf882723cf0c1fd54ed492)

## [read] Collect native facts and project them in Python

2026-10-10T02:25+08:00 · `631b7e466cc5a6474b6b47d3c5d12befb047080a`

Add bounded macOS fact batches with explicit field, action-description and relation coverage. Normalize and conservatively render them in Python while preserving native references, immutable text pages and unresolved structure.

源码或验证入口 `python/tests/test_native_facts.py`、`python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py`、`python/src/computer_use/protocol/facts.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/631b7e466cc5a6474b6b47d3c5d12befb047080a)

## [read] Discover applications and window scopes without legacy snapshots

2026-10-10T03:01+08:00 · `f0cb7c54b11bf6602496e1113ca6545de72c0b3e`

源码或验证入口 `python/tests/test_execution_engine.py`、`python/tests/test_native_directory.py`、`python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f0cb7c54b11bf6602496e1113ca6545de72c0b3e)

## [read] Align v5 design and execution SDD with native discovery

2026-10-10T03:08+08:00 · `612fc73412ee637bbadc0975bfc75dbdc2bdb699`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/612fc73412ee637bbadc0975bfc75dbdc2bdb699)

## [read] Capture native windows independently of accessibility nodes

2026-10-10T03:26+08:00 · `bf8dd2e100d127163a034603294bb92c30ce7441`

源码或验证入口 `python/tests/test_read_lifecycle.py`、`python/tests/test_native_transport.py`、`tools/acceptance/v5-native-actions.py`、`python/src/computer_use/client/connection.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/bf8dd2e100d127163a034603294bb92c30ce7441)

[同月目录](INDEX.md)
