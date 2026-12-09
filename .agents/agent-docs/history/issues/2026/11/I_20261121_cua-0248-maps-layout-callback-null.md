---
topics: ["window-observation", "verification"]
sources: ["cua_issues:issues/CUA-0248/issue.md"]
---

# [macOS] Maps 独立 AX 布局旁路未按可空回调数据读取

原问题号 `CUA-0248`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

Swift 诊断异常退出，随后 C 诊断在 CFGetTypeID 入口也退出。


## 原记录的归因与证据

附带信息在该试验多数为 NULL；探针将其无条件桥接或取类型。


## 证据范围

探针信息不能替代 SDK 实际原列表证据。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0248/issue.md`。

[同月目录](INDEX.md)
