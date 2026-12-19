---
topics: ["window-observation", "agent-integration", "architecture"]
sources: ["git:cua-programmatic-toolkit:939ce45f1cf371b70c21575089b8c75ec6001397", "git:cua-programmatic-toolkit:27dbcbdab7abb2f79b89f17501f024ed2374b762"]
---

# [Windows] 前身 · [read] [control] Stabilize Windows observation and input 等 2 项

2026-10-20 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`tests`、`src/computer_use`、`docs/design`、`tools`。

## [read] [control] Stabilize Windows observation and input

2026-10-20T11:55+08:00 · `939ce45f1cf371b70c21575089b8c75ec6001397`

Share observation deadlines, isolate desktop discovery, preserve native text line ranges and initialize delayed providers. Recover exclusive foreground safely, retain popup/modal scope and preserve Unicode clipboard paragraphs.

源码或验证入口 `backends/windows/Wire.cs`、`backends/windows/Native.cs`、`backends/windows/Program.cs`、`backends/windows/NativeRead.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/939ce45f1cf371b70c21575089b8c75ec6001397)

## [v6][D5-windows] Organize native roles pipelines and capture worker

2026-10-20T12:31+08:00 · `27dbcbdab7abb2f79b89f17501f024ed2374b762`

源码或验证入口 `backends/windows/Wire.cs`、`backends/windows/Driver.cs`、`backends/windows/Native.cs`、`backends/windows/Program.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/27dbcbdab7abb2f79b89f17501f024ed2374b762)

[同月目录](INDEX.md)
