---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:2ae4b579c2daca05020c1b7baea66fceb7686fb6", "git:cua-programmatic-toolkit:f7f326be572fb53f78f489e41cb6e54d44439150", "git:cua-programmatic-toolkit:7c6a9ed98fd4c25a15db44e200dc23c7b688d7b9", "git:cua-programmatic-toolkit:0dbf0431035e4866ac17087ab283e47c92c46a7c", "git:cua-programmatic-toolkit:b69146ce0442f7e7a39f3acb70b53e15be40a433", "git:cua-programmatic-toolkit:8f95778b2bf709a847a4197be195ddf7c47f125c"]
---

# [Windows] 前身 · Preserve primary AXWindows diagnostic read outcomes 等 6 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/interaction`、`src/backends`、`tests/sdk`、`tests/fixtures`、`docs/design`。

## Preserve primary AXWindows diagnostic read outcomes

2026-10-30T20:20+08:00 · `2ae4b579c2daca05020c1b7baea66fceb7686fb6`

源码或验证入口 `src/backends/macos/Sources/Read/NativeWindowQueryAPI.swift`、`src/backends/macos/Sources/Read/NativeApplicationReader.swift`、`src/backends/macos/Sources/Read/NativeWindowQueryTiming.swift`、`src/backends/macos/Tests/Runtime/test_window_query_timing.py` 等。

## Allow explicit AX selection writability queries

2026-10-30T20:20+08:00 · `f7f326be572fb53f78f489e41cb6e54d44439150`

源码或验证入口 `src/backends/macos/Sources/Read/AXAttributeProfile.swift`、`src/backends/macos/Sources/Read/NativeFactCollector.swift`、`tests/run_macos.py`、`tests/sdk/protocol/test_observation_adapters.py` 等。

## Reconcile interface image scopes after capture resources

2026-10-30T20:51+08:00 · `7c6a9ed98fd4c25a15db44e200dc23c7b688d7b9`

源码或验证入口 `src/session/interface_images.py`、`src/interaction/read/views/model.py`、`src/interaction/read/views/pipeline.py`、`src/interaction/write/ui/membership.py` 等。

## Clarify captured-scope consistency versus directory coverage

2026-10-30T21:12+08:00 · `0dbf0431035e4866ac17087ab283e47c92c46a7c`

源码或验证入口 `src/interaction/read/views/collection/model.py`、`src/interaction/read/acquisition/images/composite/pipeline.py`、`docs/design/pipelines.md`。

## Reconcile interface image scopes after capture resources

2026-10-30T21:27+08:00 · `b69146ce0442f7e7a39f3acb70b53e15be40a433`

源码或验证入口 `src/session/interface_images.py`、`src/interaction/read/views/model.py`、`src/interaction/read/views/pipeline.py`、`src/interaction/write/ui/membership.py` 等。

## Clarify captured-scope consistency versus directory coverage

2026-10-30T21:27+08:00 · `8f95778b2bf709a847a4197be195ddf7c47f125c`

源码或验证入口 `src/interaction/read/views/collection/model.py`、`src/interaction/read/acquisition/images/composite/pipeline.py`、`docs/design/pipelines.md`。

[同月目录](INDEX.md)
