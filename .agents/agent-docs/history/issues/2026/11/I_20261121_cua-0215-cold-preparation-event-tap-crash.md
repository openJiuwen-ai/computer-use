---
topics: ["window-observation", "verification"]
sources: ["cua_issues:issues/CUA-0215/issue.md"]
---

# [macOS] 监听器读取非鼠标 NSEvent.eventNumber 崩溃

原问题号 `CUA-0215`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

原包实收 subtype 1 后监测进程异常退出，未发送业务移动


## 原记录的归因与证据

鼠标专用字段在生命周期通知没有合法 getter


## 证据范围

安装版冷 Obsidian 监听接收定向准备包


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0215/issue.md`。

[同月目录](INDEX.md)
