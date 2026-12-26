---
topics: ["foreground", "window-observation", "verification"]
sources: ["cua_issues:issues/CUA-0250/issue.md"]
---

# [macOS] 整链写白板标题被外部焦点守卫采样时钟竞态打断

原问题号 `CUA-0250`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

原版 Obsidian 已聚焦标题，整链在确认前被试验守卫打断。


## 原记录的归因与证据

脚本在读完焦点样本文件前取比较时刻。


## 证据范围

恢复段与原地图段分开，不能合计为一轮无恢复冷态通过。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0250/issue.md`。

[同月目录](INDEX.md)
