---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:2db358336b7736faa47bef79785b67d1b902b5c1", "git:cua-programmatic-toolkit:c63594cbd97802f1477a0de88b3ea7fc7cc33402"]
---

# [macOS] 前身 · fix(macos): preserve desktop modifier constructor metadata 等 2 项

2026-10-31 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`docs/research`、`tests`、`docs/design`。

## fix(macos): preserve desktop modifier constructor metadata

2026-10-31T01:03+08:00 · `2db358336b7736faa47bef79785b67d1b902b5c1`

Limit the candidate recipe to Computer keys, retain cumulative modifiers and paired cleanup, and audit the actual event source ID. Force Quit first effect remains unverified pending a separately approved B job.

源码或验证入口 `src/backends/macos/Sources/Control/Input.swift`、`src/backends/macos/Sources/Runtime/NativeInputActivity.swift`、`src/backends/macos/Sources/Control/NativeKeyEventRecipe.swift`、`src/backends/macos/Sources/Control/NativeKeyboardDelivery.swift` 等。

## fix: distinguish preparation effects from unsent requested input

2026-10-31T07:09+08:00 · `c63594cbd97802f1477a0de88b3ea7fc7cc33402`

源码或验证入口 `src/errors.py`、`src/interaction/write/pipeline.py`、`src/interaction/write/progress.py`、`src/interaction/write/routes/pipeline.py` 等。

[同月目录](INDEX.md)
