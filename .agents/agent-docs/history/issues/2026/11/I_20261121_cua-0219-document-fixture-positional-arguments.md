---
topics: ["window-observation", "verification", "documentation"]
sources: ["cua_issues:issues/CUA-0219/issue.md"]
---

# [macOS] 文档夹具将证据目录作为待打开文档触发真模态

原问题号 `CUA-0219`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

关窗 SDK 正确拒绝真实启动模态，待测原动作零派发


## 原记录的归因与证据

NSDocumentController 尝试将目录打开成文档，产生与目标无关的原生应用模态


## 证据范围

自有 NSDocument 夹具把目录作为裸启动参数，取原目录后准备关窗


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0219/issue.md`。

[同月目录](INDEX.md)
