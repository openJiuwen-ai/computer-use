---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0157/issue.md"]
---

# [macOS] 活动原生菜单消费给兄弟编辑框的逐字文本

原问题号 `CUA-0157`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

B 编辑框零字符；A 的菜单实际选择由第一项变第二项


## 原记录的归因与证据

菜单接收者归属约束原只用于按键；逐字写入未在每个尚未派发字符核对


## 证据范围

同 PID Electron 双窗，A 打开原生菜单，B 一次 Element.type_text(s)


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0157/issue.md`。

[同月目录](INDEX.md)
