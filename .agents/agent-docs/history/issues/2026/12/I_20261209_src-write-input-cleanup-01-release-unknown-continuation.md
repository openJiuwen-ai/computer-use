---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-INPUT-CLEANUP-01-release-unknown-continuation.md"]
---

# WRITE-INPUT-CLEANUP-01：按键释放未确认后缺少统一的继续输入边界

原始问题快照 `WRITE-INPUT-CLEANUP-01-release-unknown-continuation`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并合入当前会话分支2518044a。生产源码确认 Pair 的 releaseUnconfirmed 不阻止正常返回或后续 press；独立生产链故障注入已直接确认释放不明后仍发送正文。潜在错误输入风险优先处理，尚未据此认定真实应用出现了错误控件输入。

发现于固定前台替换计划的最终 df27 测试。该测试清理负例的联合断言失败；原日志没有打印这一场景的具体正文计数和完整receipt，因此不能把“正文已继续”写成已在实机或原日志直接证明的事实。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-INPUT-CLEANUP-01-release-unknown-continuation.md`。

[同月目录](INDEX.md)
