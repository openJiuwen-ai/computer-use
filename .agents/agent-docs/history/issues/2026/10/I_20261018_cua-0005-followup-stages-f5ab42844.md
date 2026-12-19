---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261017_cua-0005"]
sources: ["cua_issues:windows/issues/CUA-0005/issue.md#L49", "cua_issues:windows/issues/CUA-0005/issue.md#L52", "cua_issues:windows/issues/CUA-0005/issue.md#L54"]
---

# [Windows] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实际显示为一行 · 调查与处置补记

原卡 `CUA-0005` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 证据与验收

原段落标明的日期。

优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

原件 `cua_issues:windows/issues/CUA-0005/issue.md#L49`。

## 证据与验收

原段落标明的日期。

C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0005/issue.md#L52`。

## 证据与验收

原段落标明的日期。

后续因果对照：RichEdit 尾换行丢失在原始 LF、原始 CRLF、规范化 CRLF 及强制 Unicode 粘贴中均复现，已按独立机制拆至 CUA-0015。不撤销本项经典 Edit 的 CRLF 修复，也不因拆分提前关闭；本项仍缺本版原生／Web 真实应用及实际 OS 并发复制保护验收，保持 verifying。

原件 `cua_issues:windows/issues/CUA-0005/issue.md#L54`。

[原记录 · \[Windows\] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实…](I_20261017_cua-0005.md) · [同月目录](INDEX.md)
