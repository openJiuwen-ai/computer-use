---
topics: ["window-observation", "verification"]
sources: ["git:cua-programmatic-toolkit:bbb8718e09fab28de008577a634adc79e294d014"]
---

# [Windows] 前身 · [windows] Add native backend and desktop acceptance tests

2026-10-08 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/scripts`、`tools`、`docs/api`、`docs/architecture`。

## [windows] Add native backend and desktop acceptance tests

2026-10-08T20:52+08:00 · `bbb8718e09fab28de008577a634adc79e294d014`

Implement UIA and Win32 observation and input with background-first routing, authorized foreground assistance, stable window identity, and cancellation cleanup.
Validation: build and checks passed; core tests 428 passed / 17 skipped; ReAct tests 172 passed / 1 skipped; native shared, assisted, exclusive, and Notepad UI acceptance passed.

源码或验证入口 `src/client/connection.ts`、`src/backends/windows/Wire.cs`、`src/backends/windows/Input.cs`、`src/backends/windows/Native.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/bbb8718e09fab28de008577a634adc79e294d014)

[同月目录](INDEX.md)
