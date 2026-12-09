---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0138/issue.md"]
---

# [macOS] Electron 普通右键的应用活动准备先于业务事件抬窗

原问题号 `CUA-0138`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

收到一个可信 contextmenu，49/56 窗序样本上盖，早于 AXMain 和按下。


## 原记录的归因与证据

无 WID 应用活动通知触发宿主提前 focus/show。


## 证据范围

原 Electron 初态右键仍需独立复验。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0138/issue.md`。

[同月目录](INDEX.md)
