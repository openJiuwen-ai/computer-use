---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0394/issue.md"]
---

# [macOS] Blender 定向 Shift+F4 回报已派发但编辑区未切为 Console

原问题号 `CUA-0394`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-038。

## 现象与触发条件

从已载入颜色管理夹具的目标编辑区发一次定向 Shift+F4，核对同区域是否变为 Python Console。

两次按键分别在 6.74 和 6.92 秒后报已派发，工作区未显示可识别的 Console。后续任务已通过，但两次原调用效果仍有缺口。

attempt-001 归档结果效果待确认，入口 public_sdk_scripted，驱动 SHA-256 9dcbfb02a26f7ad69a97ebdc8c0d9239c87abf3e651080b36699e2e294e07467，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为内部编辑区选择。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0394/issue.md`。

[同月目录](INDEX.md)
