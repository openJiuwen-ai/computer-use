---
topics: ["input-routing", "verification"]
sources: ["cua_issues:issues/CUA-0061/issue.md"]
---

# [macOS] Canvas 严格验收用守卫交集或计划轨迹把未覆盖的实际拖动判通过

原问题号 `CUA-0061`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

守卫部分相交或很晚已越界的实际派发仍可能看作全程遮挡。


## 原记录的归因与证据

缺少从真实原生轨迹到当次独立 Quartz 时钟几何的关联。


## 证据范围

真实冷态在当前原窗口需独立复验。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0061/issue.md`。

[同月目录](INDEX.md)
