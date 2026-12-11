---
topics: ["window-observation", "verification"]
sources: ["cua_issues:issues/CUA-0202/issue.md"]
---

# [macOS] 首移夹具把隐藏 RenderWidgetHostView 的 hitTest 当成测量准入

原问题号 `CUA-0202`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

真实隐藏内容尚未测流便被夹具停止


## 原记录的归因与证据

把可见的点命中作为观察隐藏视图的前提


## 证据范围

自有窗口确实隐藏，原 NSView.hitTest 可略过隐藏子视图


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0202/issue.md`。

[同月目录](INDEX.md)
