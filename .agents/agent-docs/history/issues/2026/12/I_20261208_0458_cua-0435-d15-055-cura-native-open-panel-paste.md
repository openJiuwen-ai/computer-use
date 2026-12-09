---
topics: ["input-routing"]
sources: ["cua_issues:issues/CUA-0435/issue.md"]
---

# [macOS] Cura 原生打开面板的路径粘贴已派发却保持原值

原问题号 `CUA-0435`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-055。

## 现象与触发条件

打开原生文件面板的“前往文件夹”，确认路径字段的焦点后分别针对父面板和真实子面板定向 paste。

两次均报告已派发，原路径仍未改变。同一字段元素 type_text 填入路径并打开指定 OBJ。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为粘贴交付机制。 P3。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0435/issue.md`。

[同月目录](INDEX.md)
