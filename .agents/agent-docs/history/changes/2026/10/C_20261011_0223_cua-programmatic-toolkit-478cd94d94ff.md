---
topics: ["input-routing", "architecture", "window-observation"]
sources: ["git:cua-programmatic-toolkit:478cd94d94ffaa8fe655c7ea1973c9ac978d7ef2", "git:cua-programmatic-toolkit:97c0a38a65fa7944d279f432860c8c744ac6fcf8", "git:cua-programmatic-toolkit:87c10272e882e49855762c9578fac67fda5670af", "git:cua-programmatic-toolkit:3aca49deb9a19542519732bed1c043235be898b8", "git:cua-programmatic-toolkit:695f08282359835fb381a7d0bac214a0c9e4a713", "git:cua-programmatic-toolkit:e271a06e26c3246010dd25c1626a3ec4dfad9196", "git:cua-programmatic-toolkit:dea34df178061374918a0fb7ae64b1ca88842770"]
---

# [Linux] 前身 · [control] Route v5 desktop input through scoped native contracts 等 7 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`python`、`tests/fixtures`、`tools`、`docs/status`。

## [control] Route v5 desktop input through scoped native contracts

2026-10-11T02:23+08:00 · `478cd94d94ffaa8fe655c7ea1973c9ac978d7ef2`

源码或验证入口 `tools/acceptance/v5-desktop-input.py`、`python/src/computer_use/client/native.py`、`python/tests/test_native_desktop_input.py`、`python/src/computer_use/execution/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/478cd94d94ffaa8fe655c7ea1973c9ac978d7ef2)

## [control][read] document Linux v5 keyboard pipeline and acceptance

2026-10-11T10:19+08:00 · `97c0a38a65fa7944d279f432860c8c744ac6fcf8`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/97c0a38a65fa7944d279f432860c8c744ac6fcf8)

## [control] add transactional Linux v5 clipboard paste

2026-10-11T10:51+08:00 · `87c10272e882e49855762c9578fac67fda5670af`

源码或验证入口 `tools/acceptance/v5-linux-paste.py`、`python/tests/test_linux_native_text.py`、`python/tests/test_linux_native_paste.py`、`python/tests/test_linux_native_clipboard.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/87c10272e882e49855762c9578fac67fda5670af)

## [control][read] document Linux v5 paste pipeline and acceptance

2026-10-11T10:59+08:00 · `3aca49deb9a19542519732bed1c043235be898b8`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3aca49deb9a19542519732bed1c043235be898b8)

## [control] add image-bound Linux v5 pointer execution

2026-10-11T11:14+08:00 · `695f08282359835fb381a7d0bac214a0c9e4a713`

源码或验证入口 `tools/acceptance/v5-linux-pointer.py`、`python/tests/test_linux_native_pointer.py`、`python/tests/test_linux_pointer_events.py`、`src/backends/linux/tests/v5_pointer_fixture.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/695f08282359835fb381a7d0bac214a0c9e4a713)

## [control][read] document Linux v5 pointer and capture readiness gap

2026-10-11T11:19+08:00 · `e271a06e26c3246010dd25c1626a3ec4dfad9196`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e271a06e26c3246010dd25c1626a3ec4dfad9196)

## [control] add live-object Linux element pointer execution

2026-10-11T12:04+08:00 · `dea34df178061374918a0fb7ae64b1ca88842770`

源码或验证入口 `python/tests/test_linux_native_action.py`、`tools/acceptance/v5-linux-element-pointer.py`、`python/src/computer_use/protocol/execution.py`、`python/tests/test_linux_native_element_pointer.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/dea34df178061374918a0fb7ae64b1ca88842770)

[同月目录](INDEX.md)
