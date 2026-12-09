---
topics: ["target-binding", "input-routing", "window-observation"]
sources: ["git:cua-programmatic-toolkit:91afdc078838a13ca3aae26645294dc61f244e2e", "git:cua-programmatic-toolkit:db2ecdf32767ac5cb2fc33025d8c41f6dbd36d42", "git:cua-programmatic-toolkit:e763ff072109b9d4b865f028bc114591f5005864", "git:cua-programmatic-toolkit:70017ea09e0e37b686b42f1cd1da7d65bd8dbf47"]
---

# [Windows] 前身 · [control] Add Windows v5 receiver preparation and keyboard units 等 4 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`python`、`tests/fixtures`、`tools`。

## [control] Add Windows v5 receiver preparation and keyboard units

2026-10-12T00:21+08:00 · `91afdc078838a13ca3aae26645294dc61f244e2e`

源码或验证入口 `src/backends/windows/Program.cs`、`src/backends/windows/NativeStore.cs`、`python/tests/test_windows_v5_read.py`、`src/backends/windows/NativeRuntime.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/91afdc078838a13ca3aae26645294dc61f244e2e)

## [control] Complete clipboard text formats before binding their sequence

2026-10-12T06:15+08:00 · `db2ecdf32767ac5cb2fc33025d8c41f6dbd36d42`

源码或验证入口 `src/backends/windows/NativeClipboard.cs`、`src/backends/windows/NativeClipboardWin32.cs`、`src/backends/windows/Tests/NativePasteTests.cs`、`src/backends/windows/README.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/db2ecdf32767ac5cb2fc33025d8c41f6dbd36d42)

## [control] Keep installation launch outside UI receiver preparation

2026-10-12T08:03+08:00 · `e763ff072109b9d4b865f028bc114591f5005864`

源码或验证入口 `python/src/computer_use/execution/engine.py`、`tests/fixtures/v5-driver.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e763ff072109b9d4b865f028bc114591f5005864)

## [read] Resolve installed apps through native window identity hints

2026-10-12T12:44+08:00 · `70017ea09e0e37b686b42f1cd1da7d65bd8dbf47`

源码或验证入口 `tools/acceptance/v5-linux-app-match.py`、`python/tests/test_linux_native_launch.py`、`python/tests/test_application_matching.py`、`python/src/computer_use/protocol/directory.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/70017ea09e0e37b686b42f1cd1da7d65bd8dbf47)

[同月目录](INDEX.md)
