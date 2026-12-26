---
topics: ["window-observation", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:250acb107817cf5670681ef775b79b900a598158", "git:cua-programmatic-toolkit:3fe6e1678a8e8e6eb5cfa1ddc883fa3e56423c2b", "git:cua-programmatic-toolkit:664f376c4b9d811155a0f917159e21d37a4025e4"]
---

# 前身 · Preserve exact native modal exclusions in partial window discovery 等 3 项

2026-11-04 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/interaction`、`src/session`、`tests/sdk`、`src/backends`、`src/protocol`。

## Preserve exact native modal exclusions in partial window discovery

2026-11-04T07:12+08:00 · `250acb107817cf5670681ef775b79b900a598158`

A closed Go To sheet could remain unknown after a partial attached-tree scan and invalidate the App canvas. Reuse exact native presence evidence and carry current exclusions through the directory contract to the membership owner, retaining AX lifetim…

源码或验证入口 `src/protocol/records.py`、`src/protocol/directory.py`、`src/session/interfaces.py`、`src/interaction/query/instances/membership.py` 等。

## Retain uncertain application startup across later observations

2026-11-04T13:16+08:00 · `3fe6e1678a8e8e6eb5cfa1ddc883fa3e56423c2b`

源码或验证入口 `src/native/scopes.py`、`src/session/state.py`、`src/interaction/read/app.py`、`src/interaction/read/app_read/model.py` 等。

## Retain uncertain application startup across later observations

2026-11-04T13:34+08:00 · `664f376c4b9d811155a0f917159e21d37a4025e4`

源码或验证入口 `src/native/scopes.py`、`src/session/state.py`、`src/interaction/read/app.py`、`src/interaction/read/app_read/model.py` 等。

[同月目录](INDEX.md)
