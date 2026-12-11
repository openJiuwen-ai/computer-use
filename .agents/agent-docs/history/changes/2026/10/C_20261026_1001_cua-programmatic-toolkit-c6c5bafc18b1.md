---
topics: ["verification", "architecture"]
sources: ["git:cua-programmatic-toolkit:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# [macOS] 前身 · [control] Harden macOS write pipelines and add GA regressions

2026-10-26 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/fixtures`、`docs/archive`、`src/interaction`、`tests/sdk`。

## [control] Harden macOS write pipelines and add GA regressions

2026-10-26T10:01+08:00 · `c6c5bafc18b197c456f72884970dfb6d5386d018`

Preserve original input targets, improve click and keyboard preparation, and keep dispatch and cleanup outcomes explicit. Add regression fixtures and record local Codex comparisons, acceptance results, and remaining limits.

源码或验证入口 `src/interaction/agent/pipeline.py`、`src/interaction/write/resolution/scroll.py`、`src/backends/macos/Sources/Runtime/main.swift`、`src/backends/macos/Sources/Control/Input.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/c6c5bafc18b197c456f72884970dfb6d5386d018)

[同月目录](INDEX.md)
