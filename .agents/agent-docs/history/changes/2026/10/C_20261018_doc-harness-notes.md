---
topics: ["agent-integration", "verification"]
relations:
  related: ["I_20261017_cua-0004-fca0e3b4f"]
sources: ["cua_issues:windows/issues/CUA-0004/evidence/20261018-1954-c6-self-verification/harness-notes.md"]
---

# 本轮验证器修正

研发或验收记录。日期 2026-10-18 采用来源文件或批次日期。

024：实际日期已正确改变，旧弹窗已拒绝；断言只匹配 closed/stale 字样而未识别 fixed working window missing。025 只续接读取与清理，没有重复日期点击。

035：使用了旧 setValue 方法，AttributeError 发生在输入前；其后 nativeInvoke 语句也未执行。036 按现有 API typeText(..., {replace: True}) 与实际 Secondary Action Invoke.Invoke 续接，模态值、一次确认和最小化恢复均实测通过。原请求和失败响应哈希保留。

原件 `cua_issues:windows/issues/CUA-0004/evidence/20261018-1954-c6-self-verification/harness-notes.md`。 内容摘要 `7f3fe42287679a58`。

[相关 · \[Windows\] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭](../../../issues/2026/10/I_20261017_cua-0004-fca0e3b4f.md) · [同月目录](INDEX.md)
