---
topics: ["input-routing"]
sources: ["cua_issues:issues/CUA-0453/issue.md"]
---

# [macOS] GIMP 配置文件选择器定向粘贴未填入路径

原问题号 `CUA-0453`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D11-004。

## 现象与触发条件

打开 GIMP 的磁盘 ICC 文件选择器，定位路径字段并粘贴已有的 sRGB 配置路径。

定向 paste 已派发，路径仍空。原字段改用定向 type_text 后读到完整路径。

attempt-003 归档结果未达标，入口 codex_live_sdk，驱动 SHA-256 e7df8ff7eb793818d520aa2c0d447e4802e8f17c5c176512f0f943ca341bf940，全局许可 true。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为粘贴交付机制。 P3。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0453/issue.md`。

[同月目录](INDEX.md)
