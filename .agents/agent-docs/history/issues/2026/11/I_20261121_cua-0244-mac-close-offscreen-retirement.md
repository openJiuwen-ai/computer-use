---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0244/issue.md"]
---

# [macOS] AppKit 离屏关闭后原 WID 最终退役未知

原问题号 `CUA-0244`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

原文档收到关闭，旧引用仍 observation_incomplete

原文档确实关闭，但目录或对象仍离屏存续。


## 原记录的归因与证据

关闭动作及文档 windowWillClose 可确认，系统物理退役证据独立

文档关闭回调与 native object/WindowServer 资源寿命相互独立。


## 证据范围

离屏原 WID 最终退役样本


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0244/issue.md`。

[同月目录](INDEX.md)
