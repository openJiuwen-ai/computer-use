---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0048/issue.md"]
---

# [macOS] 普通冷窗 Command 和兄弟窗接力用 AXMain 抬窗

原问题号 `CUA-0048`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

快捷键真实到达，但原窗在背景准备阶段越过守卫。


## 原记录的归因与证据

设置 AXMain 会 makeKeyAndOrderFront，按 PID 焦点不能证明桌面层序。


## 证据范围

Chromium 隐藏/不可查标题、冷兄弟和不同命令须独立验收。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0048/issue.md`。

[同月目录](INDEX.md)
