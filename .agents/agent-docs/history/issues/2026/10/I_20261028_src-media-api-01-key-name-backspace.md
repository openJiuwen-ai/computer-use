---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-API-01-key-name-backspace.md"]
---

# MEDIA-API-01：Backspace / BackSpace 命名门槛

原始问题快照 `MEDIA-API-01-key-name-backspace`。日期 2026-10-28 采用原件引用的最早有日期批次。

## 来源所载现象

D07-069 请求 await app.pressKey("Backspace") 本地 validation 拒绝，Effect: no action dispatched；同块后续六个调用未执行。原 MCP transport，client id4／execution3。

开发源码 [本机路径] 中 src/protocol/validation.py:53 对 _ORDINARY 严格比较；src/client/computer.py:51 的 _key 包装为 localFailure。Computer/UI/Element.pressKey（126/177/245行）均先验证再进入 act／operation／_act。因此没有目标准备或原生派发，不是后台输入路线失败。


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-API-01-key-name-backspace.md`。

[同月目录](INDEX.md)
