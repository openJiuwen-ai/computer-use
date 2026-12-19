---
topics: ["project-evolution"]
sources: ["cua_issues:linux/issues/CUA-0004/issue.md"]
---

# [Linux] AT-SPI 本地代理析构回调导致原生驱动 SIGSEGV

原问题号 `CUA-0004`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-10-19。

## 现象与触发条件

冷 App 输入 abc 实际成功，接续焦点检查遇驱动 EOF。


## 原记录的归因与证据

libatspi 2.60.4 析构同步发 defunct，先读取 event.source 使 GI 在旧包装器析构时包装同一代理。


## 证据范围

限已复现的回调生命周期。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:linux/issues/CUA-0004/issue.md`。

[同月目录](INDEX.md)
