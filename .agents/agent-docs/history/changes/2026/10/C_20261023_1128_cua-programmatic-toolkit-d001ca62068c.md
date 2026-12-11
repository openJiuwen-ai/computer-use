---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:d001ca62068c1fe591561221188da47ec7d6f922", "git:cua-programmatic-toolkit:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# 前身 · [read] Collect raw geometry and range metadata across platforms 等 2 项

2026-10-23 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/sdk`、`src/interaction`、`tests/backends`、`src/protocol`。

## [read] Collect raw geometry and range metadata across platforms

2026-10-23T11:28+08:00 · `d001ca62068c1fe591561221188da47ec7d6f922`

源码或验证入口 `src/native/semantics.py`、`src/interaction/read/facts/normalize.py`、`src/interaction/read/presentation/compact.py`、`src/interaction/read/presentation/fallback.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d001ca62068c1fe591561221188da47ec7d6f922)

## [read] Unify native observations across platform adapters

2026-10-23T16:47+08:00 · `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`

Migrate native node and relation responses to protocol 6 and normalize them
into an immutable NativeObservation before shared presentation. Preserve

源码或验证入口 `src/native/port.py`、`src/protocol/facts.py`、`tools/native/native.py`、`src/native/semantics.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5)

[同月目录](INDEX.md)
