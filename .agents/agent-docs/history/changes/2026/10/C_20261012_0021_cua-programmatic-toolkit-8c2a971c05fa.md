---
topics: ["foreground", "window-observation", "verification"]
sources: ["git:cua-programmatic-toolkit:8c2a971c05faa5e30f510be695bb0bc51b6cbd19", "git:cua-programmatic-toolkit:af86d2d8f05c8df7f3d80d54f4af75abda22bd39", "git:cua-programmatic-toolkit:c4280a043324d243d04287b02cdbcf82e316c01a", "git:cua-programmatic-toolkit:67a3b3ef9ba03662043c919c5210a989e39cc005"]
---

# 前身 · [read] Show Windows focus capability from declared native support 等 4 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`docs/design`、`docs/proposals`、`docs/status`。

## [read] Show Windows focus capability from declared native support

2026-10-12T00:21+08:00 · `8c2a971c05faa5e30f510be695bb0bc51b6cbd19`

源码或验证入口 `python/tests/test_control_semantics.py`、`python/src/computer_use/native_semantics.py`、`python/tests/test_windows_control_semantics.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8c2a971c05faa5e30f510be695bb0bc51b6cbd19)

## [control] Retain live focus candidates across asynchronous native events

2026-10-12T04:50+08:00 · `af86d2d8f05c8df7f3d80d54f4af75abda22bd39`

源码或验证入口 `python/tests/test_linux_native.py`、`python/tests/test_linux_native_accessibility.py`、`python/tests/test_linux_native_sequence_receiver.py`、`src/backends/linux/src/computer_use_linux/native_accessibility.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/af86d2d8f05c8df7f3d80d54f4af75abda22bd39)

## [control] Bound initial AT-SPI focus lookup to its first match

2026-10-12T05:21+08:00 · `c4280a043324d243d04287b02cdbcf82e316c01a`

源码或验证入口 `python/tests/test_linux_native_sequence_receiver.py`、`src/backends/linux/src/computer_use_linux/native_sequence_receiver.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/c4280a043324d243d04287b02cdbcf82e316c01a)

## [control] Document cold focus lookup and native task verification

2026-10-12T05:23+08:00 · `67a3b3ef9ba03662043c919c5210a989e39cc005`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/67a3b3ef9ba03662043c919c5210a989e39cc005)

[同月目录](INDEX.md)
