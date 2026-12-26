---
topics: ["target-binding"]
sources: ["cua_issues:issues/CUA-0275/issue.md"]
---

# [macOS] 同 PID 冷态列表按键错投兄弟主窗

原问题号 `CUA-0275`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

定向标原 WID，业务 Down 由兄弟窗收件


## 原记录的归因与证据

应用 AXFocusedWindow 与 Quartz WID 不保证 AppKit 当时键盘选择


## 证据范围

现有证据自有 AppKit、指定冷态


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0275/issue.md`。

[同月目录](INDEX.md)
