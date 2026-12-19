---
topics: ["project-evolution"]
sources: ["cua_issues:linux/issues/CUA-0001/issue.md"]
---

# [Linux] 无 Text 接口的可编辑数字框不能执行原元素全文替换

原问题号 `CUA-0001`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-10-19。

## 现象与触发条件

原 Shotcut 数字框拒绝替换 Top 为 84。


## 原记录的归因与证据

以 Text 接口为前提误拒绝可键入目标，单次 nativeFocus 也不能保证内部编辑焦点。


## 证据范围

普通插入和无法确认 caret 的场景未扩大。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:linux/issues/CUA-0001/issue.md`。

[同月目录](INDEX.md)
