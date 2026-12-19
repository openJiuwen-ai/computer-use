---
topics: ["window-observation", "verification"]
sources: ["cua_issues:issues/CUA-0131/issue.md"]
---

# [macOS] 研究观察器遇非有限 AX 几何导致 JSON 编码中断

原问题号 `CUA-0131`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

真实 Maps 初次临时窗读失败，写后观察异常也可使派发未落盘。


## 原记录的归因与证据

JSON 直接编码，同时在保存派发前执行可失败的观察。


## 证据范围

属于独立研究工具。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0131/issue.md`。

[同月目录](INDEX.md)
