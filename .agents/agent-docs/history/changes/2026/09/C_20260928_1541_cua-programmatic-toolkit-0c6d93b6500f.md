---
topics: ["window-observation", "verification"]
sources: ["git:cua-programmatic-toolkit:0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d", "git:cua-programmatic-toolkit:f3dbf83cc65ab7ce9119e3ccc714fdaa27d20452"]
---

# 前身 · [control] Separate native state ownership, observation, and input components 等 2 项

2026-09-28 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/status`、`docs/architecture`、`docs/archive`、`docs/proposals`。

## [control] Separate native state ownership, observation, and input components

2026-09-28T15:41+08:00 · `0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d`

Keep the Swift target, driver identity, native call order, request lifetime, retry budgets, and input routes unchanged. Extract shared state owners and narrow accessors; separate runtime, read, control, and preview sources.
Verify 213 original members and command branches plus 46 byte-identical support modules, public API equivalence, clean builds, mechanism tests, desktop operations, and two reviewed ReAct tasks.

源码或验证入口 `src/backends/macos/Sources/main.swift`、`src/backends/macos/Sources/Input.swift`、`src/backends/macos/Sources/AXRead.swift`、`src/backends/macos/Sources/Driver.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/0c6d93b6500fcf9cb7d7b425a607e8894db5ba2d)

## [read] Complete repository organization and final verification record

2026-09-28T15:48+08:00 · `f3dbf83cc65ab7ce9119e3ccc714fdaa27d20452`

Archive the implemented organization plan behind its stable original entry, document each deletion and retained dynamic or compatibility entry, and audit every plan chapter and completion criterion.
Verify a fresh source archive without prior build products: 372 core tests, 104 ReAct tests, 9 Human tests with one explicit skip, 28 experience tests, 11 acceptance tests, 7 trace-reader tests, native mechanisms, preview build, and public API equiva…

源码或验证入口 `src/library/learning/index.ts`、`docs/README.md`、`docs/proposals/README.md`、`docs/archive/designs/README.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/f3dbf83cc65ab7ce9119e3ccc714fdaa27d20452)

[同月目录](INDEX.md)
