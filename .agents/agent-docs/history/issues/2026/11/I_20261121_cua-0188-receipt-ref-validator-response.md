---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0188/issue.md"]
---

# [macOS] 字段续读验收器在回包上要求只存在于请求的 query

原问题号 `CUA-0188`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

真实原生完成事件和解码响应已有，报告漏记 command_end


## 原记录的归因与证据

在回包重查 params.query，没有按请求身份关联


## 证据范围

P129 原始带请求号、跟踪号的 inspect nodes 记录回放


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0188/issue.md`。

[同月目录](INDEX.md)
