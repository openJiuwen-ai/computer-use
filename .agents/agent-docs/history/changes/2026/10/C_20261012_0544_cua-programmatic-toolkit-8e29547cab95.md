---
topics: ["window-observation", "verification", "architecture"]
sources: ["git:cua-programmatic-toolkit:8e29547cab959b6d0e1476c1926826927b727ba3", "git:cua-programmatic-toolkit:cb32ae96ca52415915f4067c19a5a575c687b5c7", "git:cua-programmatic-toolkit:f969e47debd05b71a3bed719bb40d4ed7473492d", "git:cua-programmatic-toolkit:5883c53a4722932eafc4b4f2a241f85c05a836cd", "git:cua-programmatic-toolkit:b00d9a0c39124c624bd3af5ba795e459de73a659", "git:cua-programmatic-toolkit:3785ea08634393bf3226e85944eccc576f09c5bf", "git:cua-programmatic-toolkit:e10d9ef7250fd4a732b0fb51273bad33a5bf6c4c"]
---

# 前身 · [read] Expose UIA table and selection facts through shared projection 等 7 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`docs/design`、`docs/status`、`docs/proposals`。

## [read] Expose UIA table and selection facts through shared projection

2026-10-12T05:44+08:00 · `8e29547cab959b6d0e1476c1926826927b727ba3`

源码或验证入口 `src/backends/windows/NativeRead.cs`、`python/tests/test_windows_v5_read.py`、`src/backends/windows/NativeRuntime.cs`、`python/src/computer_use/native_semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8e29547cab959b6d0e1476c1926826927b727ba3)

## [read] Document UIA table facts and verification boundaries

2026-10-12T05:46+08:00 · `cb32ae96ca52415915f4067c19a5a575c687b5c7`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cb32ae96ca52415915f4067c19a5a575c687b5c7)

## [read] Discover bounded AT-SPI table viewport candidates

2026-10-12T06:48+08:00 · `f969e47debd05b71a3bed719bb40d4ed7473492d`

源码或验证入口 `tools/acceptance/v5-linux-tables.py`、`python/tests/test_linux_table_viewport.py`、`python/src/computer_use/native_semantics.py`、`python/tests/test_linux_table_projection.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f969e47debd05b71a3bed719bb40d4ed7473492d)

## [read] Record viewport contracts and real GTK Qt acceptance

2026-10-12T06:50+08:00 · `5883c53a4722932eafc4b4f2a241f85c05a836cd`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5883c53a4722932eafc4b4f2a241f85c05a836cd)

## [read] Reuse native facts across paged graph queries

2026-10-12T07:21+08:00 · `b00d9a0c39124c624bd3af5ba795e459de73a659`

Batch unresolved page objects in shared Python and reuse cached facts across overlapping content relations. Preserve original observation dependencies, query scope, ambiguity checks, node budgets and one-operation dispatch.
Validate GTK and Qt table reads plus original AppKit button callbacks. Record the separate named-wrapper containment limitation without weakening action checks.

源码或验证入口 `tools/acceptance/v5-child-pages.py`、`python/tests/test_query_prefetch.py`、`python/src/computer_use/execution/graph.py`、`docs/status/known-issues.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b00d9a0c39124c624bd3af5ba795e459de73a659)

## [read] Record query batching acceptance and remaining scope

2026-10-12T07:24+08:00 · `3785ea08634393bf3226e85944eccc576f09c5bf`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3785ea08634393bf3226e85944eccc576f09c5bf)

## [read] Normalize AppKit probe children and retain malformed-provider coverage

2026-10-12T08:14+08:00 · `e10d9ef7250fd4a732b0fb51273bad33a5bf6c4c`

源码或验证入口 `tools/acceptance/v5-child-pages.py`、`tests/fixtures/NativeChildPagesProbe.swift`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e10d9ef7250fd4a732b0fb51273bad33a5bf6c4c)

[同月目录](INDEX.md)
