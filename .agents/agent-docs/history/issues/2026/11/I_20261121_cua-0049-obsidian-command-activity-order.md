---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0049/issue.md"]
---

# [macOS] 原 Obsidian 冷窗普通 Cmd+O 的进程活动通知在实际键前抬窗

原问题号 `CUA-0049`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

通知后约 45 ms 原 WID 6819 越过守卫，约 504 ms 后才发首业务键，回执报告未切前台。


## 原记录的归因与证据

无 WID 的活动准备会建立应用级局部状态及改变窗口排序，PID 焦点仍稳定。


## 证据范围

普通 Cmd+O 同机制修复需独立真机。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0049/issue.md`。

[同月目录](INDEX.md)
