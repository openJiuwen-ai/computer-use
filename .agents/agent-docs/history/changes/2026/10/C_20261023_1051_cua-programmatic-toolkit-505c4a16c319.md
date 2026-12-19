---
topics: ["action-receipts", "input-routing", "window-observation", "architecture"]
sources: ["git:cua-programmatic-toolkit:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 前身 · [control] Redesign click dispatch and observation pipelines

2026-10-23 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/interaction`、`src/backends`、`tests/sdk`、`docs/research`、`docs/archive`。

## [control] Redesign click dispatch and observation pipelines

2026-10-23T10:51+08:00 · `505c4a16c31957ad80dc5b467a0000540ac488e5`

Introduce negotiated click routes with fixed native delivery, scoped preparation, and no replay after possible dispatch across macOS, Windows, and Linux.
Add macOS native row selection, isolate private pointer capabilities, and preserve target and hit-test evidence.

源码或验证入口 `src/native/port.py`、`src/client/images.py`、`src/native/scopes.py`、`src/pipeline/core.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/505c4a16c31957ad80dc5b467a0000540ac488e5)

[同月目录](INDEX.md)
