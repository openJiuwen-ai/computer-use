---
topics: ["window-observation", "build-runtime", "documentation"]
sources: ["git:cua-programmatic-toolkit:8cbf5e1075a57be108f9259ef6e3ab9bdcb1ca34", "git:cua-programmatic-toolkit:46896d76c2e03351c0045dc644f3ecc9ea124e82", "git:cua-programmatic-toolkit:2441342805b95ab435efa2a83a9705d7ae6d6335", "git:cua-programmatic-toolkit:8bba5a823b4679794c39aa0a279124c39898ee82"]
---

# [Windows] 前身 · [read] Add isolated Windows v5 lifecycle and raw UIA observation backend 等 4 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`python`、`docs/design`、`docs/proposals`、`docs/status`。

## [read] Add isolated Windows v5 lifecycle and raw UIA observation backend

2026-10-11T22:08+08:00 · `8cbf5e1075a57be108f9259ef6e3ab9bdcb1ca34`

源码或验证入口 `src/backends/windows/Wire.cs`、`src/backends/windows/Native.cs`、`src/backends/windows/Program.cs`、`src/backends/windows/NativeRead.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8cbf5e1075a57be108f9259ef6e3ab9bdcb1ca34)

## [read] [control] Normalize Windows UIA facts and declared object capabilities

2026-10-11T23:50+08:00 · `46896d76c2e03351c0045dc644f3ecc9ea124e82`

源码或验证入口 `python/src/computer_use/native_semantics.py`、`python/tests/test_windows_control_semantics.py`、`python/src/computer_use/observation/native_facts.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/46896d76c2e03351c0045dc644f3ecc9ea124e82)

## [control] [read] Add Windows v5 object units and independent pixel capture

2026-10-11T23:50+08:00 · `2441342805b95ab435efa2a83a9705d7ae6d6335`

源码或验证入口 `src/backends/windows/Program.cs`、`python/tests/test_windows_host.py`、`src/backends/windows/NativeRead.cs`、`src/backends/windows/NativeStore.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/2441342805b95ab435efa2a83a9705d7ae6d6335)

## docs: Record Windows v5 object execution and host migration evidence

2026-10-11T23:56+08:00 · `8bba5a823b4679794c39aa0a279124c39898ee82`

源码或验证入口 `src/backends/windows/README.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8bba5a823b4679794c39aa0a279124c39898ee82)

[同月目录](INDEX.md)
