---
topics: ["verification", "documentation"]
sources: ["cua_issues:issues/CUA-0220/issue.md"]
---

# [macOS] 保存验收器要求文档终结回调继续暴露已卸下的 WID

原问题号 `CUA-0220`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

真实 Save 已写盘，却被判为原窗关闭未证


## 原记录的归因与证据

以文档回调当时仍存在窗口控制器为假设，真实回调记录 WID -1


## 证据范围

原文档最后窗口控制器移除后记录 AppKit 文档 close 回调


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0220/issue.md`。

[同月目录](INDEX.md)
