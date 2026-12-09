---
topics: ["input-routing", "verification"]
sources: ["cua_issues:issues/CUA-0304/issue.md"]
---

# [macOS] 隐藏 Chromium 采集见证器按预乘像素误判输入框没有描边

原问题号 `CUA-0304`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

两个流均报零橙色，白色被计入非白


## 原记录的归因与证据

直接对低 alpha 的预乘 BGRA 应用未预乘阈值


## 证据范围

仅覆盖留存首末帧，无法推出确切首次绘制时刻


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0304/issue.md`。

[同月目录](INDEX.md)
