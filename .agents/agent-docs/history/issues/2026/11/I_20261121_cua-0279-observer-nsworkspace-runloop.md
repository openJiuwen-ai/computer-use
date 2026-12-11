---
topics: ["foreground", "window-observation", "verification"]
sources: ["cua_issues:issues/CUA-0279/issue.md"]
---

# [macOS] 桌面观察器不运行主循环误报前台不变

原问题号 `CUA-0279`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

隔离 Code 实际持有前台时旧取样仍报 WPS


## 原记录的归因与证据

NSWorkspace 读取所在观察器未处理主运行循环


## 证据范围

未逐样本复算全部历史流程


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0279/issue.md`。

[同月目录](INDEX.md)
