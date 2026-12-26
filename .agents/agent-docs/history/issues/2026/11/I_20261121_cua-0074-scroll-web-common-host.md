---
topics: ["target-binding", "input-routing", "agent-integration"]
sources: ["cua_issues:issues/CUA-0074/issue.md"]
---

# [macOS] 显式网页内层滚轮经共同宿主错投透明兄弟层

原问题号 `CUA-0074`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

内区保持 84，覆盖区 0→85，普通 Element.scroll 报已派发。


## 原记录的归因与证据

共用的 AXScrollArea 被误作接收者正证。


## 证据范围

窄条和完全重叠另验。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0074/issue.md`。

[同月目录](INDEX.md)
