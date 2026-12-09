---
topics: ["window-observation", "verification", "preview"]
sources: ["git:cua-programmatic-toolkit:2e7d943d2c934cfcfe35f0dc51df264d73e3547e", "git:cua-programmatic-toolkit:175b72bfd5523665735709284ac7e30e4439b374", "git:cua-programmatic-toolkit:47964c0c53e746a03491675431a7fb49cf78962c", "git:cua-programmatic-toolkit:e5c729c69ea7ac50474b9f51fd504bed5692da7c", "git:cua-programmatic-toolkit:4b8ae147b951a577bec5e494823457a1d1d4e851", "git:cua-programmatic-toolkit:5eda9cc2f8313b4a33d8e45958def6379a15e153", "git:cua-programmatic-toolkit:8eb93f22d7f6b0fe350d957d77fa78f99ed340c3"]
---

# 前身 · [read] Record wide accessibility collection acceptance 等 7 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tests`、`src/computer_use`、`docs/status`、`tests/fixtures`、`skills`。

## [read] Record wide accessibility collection acceptance

2026-10-16T04:45+08:00 · `2e7d943d2c934cfcfe35f0dc51df264d73e3547e`

源码或验证入口 `docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/2e7d943d2c934cfcfe35f0dc51df264d73e3547e)

## [control] Add menu fixture without an accessible title

2026-10-16T05:08+08:00 · `175b72bfd5523665735709284ac7e30e4439b374`

源码或验证入口 `tests/fixtures/InactiveMenuProbe.swift`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/175b72bfd5523665735709284ac7e30e4439b374)

## [control] Record Preview task and native menu regression evidence

2026-10-16T05:24+08:00 · `47964c0c53e746a03491675431a7fb49cf78962c`

源码或验证入口 `docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/47964c0c53e746a03491675431a7fb49cf78962c)

## [read] Expose confirmed window source gaps without changing scope

2026-10-16T06:31+08:00 · `e5c729c69ea7ac50474b9f51fd504bed5692da7c`

源码或验证入口 `src/computer_use/observation/app.py`、`tests/test_window_menus.py`、`tests/test_app_observation.py`、`tests/test_native_directory.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e5c729c69ea7ac50474b9f51fd504bed5692da7c)

## [read] Preserve relation continuations across batched queries

2026-10-16T06:50+08:00 · `4b8ae147b951a577bec5e494823457a1d1d4e851`

源码或验证入口 `tools/acceptance/v5-wide-read.py`、`src/computer_use/execution/graph.py`、`backends/macos/Sources/Read/AXRelationReader.swift`、`tests/test_query_prefetch.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4b8ae147b951a577bec5e494823457a1d1d4e851)

## [read] Expose native menu shortcuts in observations

2026-10-16T07:28+08:00 · `5eda9cc2f8313b4a33d8e45958def6379a15e153`

Collect advertised AX menu shortcut facts and decode their modifier mask in the shared Python observation layer while retaining raw facts and operation references.

源码或验证入口 `tools/acceptance/v5-menu-read.py`、`src/computer_use/observation/reader.py`、`src/computer_use/observation/shortcuts.py`、`backends/macos/Sources/Runtime/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/5eda9cc2f8313b4a33d8e45958def6379a15e153)

## [read] Preserve driver cleanup diagnostics after disconnect

2026-10-16T08:17+08:00 · `8eb93f22d7f6b0fe350d957d77fa78f99ed340c3`

Drain stderr through process retirement with per-process buffers, trace maps, and source PIDs. Keep old diagnostics out of successor failure context and preserve incomplete final lines.

源码或验证入口 `src/computer_use/client/connection.py`、`tests/fixtures/deadline-driver.py`、`tests/test_connection_diagnostics.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8eb93f22d7f6b0fe350d957d77fa78f99ed340c3)

[同月目录](INDEX.md)
