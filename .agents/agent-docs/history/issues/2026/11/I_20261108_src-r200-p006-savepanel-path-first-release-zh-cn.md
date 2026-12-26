---
topics: ["target-binding"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P006-savepanel-path-first-release.zh-CN.md"]
---

# R200-P006 · 保存面板路径续写跨接收者串写

原始问题快照 `R200-P006-savepanel-path-first-release.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

承接前轮 R29。早先一次原 Save As Element 输入绝对路径，斜杠进入新 Go To 字段，紧接的 v 进入旧文件名框，剩余正文被模态边界挡住。原记录未证明首次续写资格。

当前 Worker02 的独立同机制实验只输入一个斜杠。唯一请求在输入前记录 capture accepted，随后一对定向事件。独立 AX 查到同一面板的新直接 Go To 字段为 /，原文件名仍空。没有发送第二字符或保存。此证据证明可在已捕获的 SavePanel 路线等待同一前缀交接。它不能回填此前失败当时的 capture 状态。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P006-savepanel-path-first-release.zh-CN.md`。

[同月目录](INDEX.md)
