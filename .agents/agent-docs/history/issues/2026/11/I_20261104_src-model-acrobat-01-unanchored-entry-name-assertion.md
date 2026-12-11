---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-ACROBAT-01-unanchored-entry-name-assertion.md"]
---

# MODEL-ACROBAT-01 — 未锚定应用目录记录的字段断言误用

原始问题快照 `MODEL-ACROBAT-01-unanchored-entry-name-assertion`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：作者诊断错误已纠正；纯本地前置失败，无SDK/core输入。

2026-11-04 ACROBAT-OBSERVE-01 当前独立开发复验中，session550777346e37/003误断言未锚定ApplicationEntry.application_name为显示名。实际display_name为Adobe Acrobat、application_name为None，003在任何native QUERY前失败。004只纠正这个本地字段假设，沿原发布实例查询surfaces；不是旧输入重放，也不是SDK目录信息丢失。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-ACROBAT-01-unanchored-entry-name-assertion.md`。

[同月目录](INDEX.md)
