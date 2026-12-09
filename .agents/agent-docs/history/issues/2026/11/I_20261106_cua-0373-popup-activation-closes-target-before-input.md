---
topics: ["foreground", "window-observation", "build-runtime"]
sources: ["cua_issues:issues/CUA-0373/issue.md"]
---

# [macOS] 后台 AppKit 菜单被 SDK 激活准备提前关闭

原问题号 `CUA-0373`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-06。

## 现象与触发条件

公开坐标调用先激活，菜单已关闭后才检查派发


## 原记录的归因与证据

视觉来源缺少与真实菜单关联，误选 foregroundWindowPoint


## 证据范围

当前构建状态需结合关联台账核对


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0373/issue.md`。

[同月目录](INDEX.md)
