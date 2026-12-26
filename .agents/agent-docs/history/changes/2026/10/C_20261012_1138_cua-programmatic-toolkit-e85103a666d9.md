---
topics: ["window-observation", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:e85103a666d9d35a0019f622fa9b9e3e6d27e7e0", "git:cua-programmatic-toolkit:eab1c50c2fd51897c7428b89bf198be505ea42c2", "git:cua-programmatic-toolkit:52cd804805825021ca246d4854ef33d8f6cfc463", "git:cua-programmatic-toolkit:16acae6941e568eaef3807db2a967c3c982ebafb", "git:cua-programmatic-toolkit:960562007493ef9bec62bec5c440f1eaf68842d2", "git:cua-programmatic-toolkit:ec10c6637081665be63f3d3e9cd2bf129179f6b7", "git:cua-programmatic-toolkit:cde0b55c8a7336dba9a888371129570a125cd705"]
---

# [Linux] 前身 · [read] Document the unified v5 native execution entry 等 7 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`docs/design`、`docs/proposals`、`docs/status`、`src/backends`。

## [read] Document the unified v5 native execution entry

2026-10-12T11:38+08:00 · `e85103a666d9d35a0019f622fa9b9e3e6d27e7e0`

Update the current SDD baseline and Windows session pipeline, retain historical source links, and record native-code compilation, stdio lifecycle and package verification without claiming Windows GUI acceptance.

源码或验证入口 `docs/design/README.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e85103a666d9d35a0019f622fa9b9e3e6d27e7e0)

## [read] Continue Linux table pages by native coordinates

2026-10-12T12:14+08:00 · `eab1c50c2fd51897c7428b89bf198be505ea42c2`

源码或验证入口 `python/tests/test_content_pages.py`、`python/tests/test_linux_table_content.py`、`python/tests/test_linux_table_viewport.py`、`src/backends/linux/src/computer_use_linux/native_facts.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/eab1c50c2fd51897c7428b89bf198be505ea42c2)

## [read] Document live table paging and Linux acceptance

2026-10-12T12:18+08:00 · `52cd804805825021ca246d4854ef33d8f6cfc463`

源码或验证入口 `docs/api/agent.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/52cd804805825021ca246d4854ef33d8f6cfc463)

## [read] Document native application matching and v5 discovery

2026-10-12T12:53+08:00 · `16acae6941e568eaef3807db2a967c3c982ebafb`

源码或验证入口 `docs/api/agent.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/16acae6941e568eaef3807db2a967c3c982ebafb)

## [read] Resolve declared window owners after application startup

2026-10-12T13:11+08:00 · `960562007493ef9bec62bec5c440f1eaf68842d2`

源码或验证入口 `python/tests/test_app_startup.py`、`python/src/computer_use/observation/app.py`、`python/tests/test_app_startup_selection.py`、`src/backends/linux/tests/v5_launch_wrapper.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/960562007493ef9bec62bec5c440f1eaf68842d2)

## [read] Document phased startup selection and native acceptance

2026-10-12T13:15+08:00 · `ec10c6637081665be63f3d3e9cd2bf129179f6b7`

源码或验证入口 `docs/api/agent.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ec10c6637081665be63f3d3e9cd2bf129179f6b7)

## [read] Respect known noneditable AT-SPI controls in replacement hints

2026-10-12T13:26+08:00 · `cde0b55c8a7336dba9a888371129570a125cd705`

源码或验证入口 `python/tests/test_linux_receiver_query.py`、`python/src/computer_use/native_semantics.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cde0b55c8a7336dba9a888371129570a125cd705)

[同月目录](INDEX.md)
