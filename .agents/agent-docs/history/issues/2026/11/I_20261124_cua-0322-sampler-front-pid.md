---
topics: ["foreground", "verification"]
sources: ["cua_issues:issues/CUA-0322/issue.md"]
---

# [macOS] 基准桌面前台 PID 采样与同时系统查询不一致

原问题号 `CUA-0322`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-24。

## 现象与触发条件

同一时间四次采样 observer PID 31543，lsappinfo PID 431。


## 原记录的归因与证据

采样字段语义或采样实现有差异。不能以该字段量化后台覆盖。


## 证据范围

修复后用同刻采样和真实激活事件复验。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0322/issue.md`。

[同月目录](INDEX.md)
