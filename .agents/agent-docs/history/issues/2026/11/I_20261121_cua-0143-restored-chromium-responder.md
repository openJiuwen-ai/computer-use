---
topics: ["target-binding"]
sources: ["cua_issues:issues/CUA-0143/issue.md"]
---

# [macOS] Chromium 恢复显示后保有键窗引用但丢失内容响应者

原问题号 `CUA-0143`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

原 AppKit 窗收全键对，页面无业务效果


## 原记录的归因与证据

应用活动、AX 窗口与键主窗引用不代表窗实际 key/main 或内容仍为 first responder；旧搜索也会耗在正文子树


## 证据范围

从未取键窗的冷单窗仍需自己的活动路线


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0143/issue.md`。

[同月目录](INDEX.md)
