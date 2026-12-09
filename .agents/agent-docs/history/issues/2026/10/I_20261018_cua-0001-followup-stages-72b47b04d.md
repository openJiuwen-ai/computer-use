---
topics: ["window-observation"]
relations:
  follows: ["I_20261017_cua-0001-13c2198b0"]
sources: ["cua_issues:windows/issues/CUA-0001/issue.md#L48", "cua_issues:windows/issues/CUA-0001/issue.md#L51", "cua_issues:windows/issues/CUA-0001/issue.md#L53"]
---

# [Windows] Windows Skill 仍称完整 App 读取会重新编号，与实际会话稳定引用及共享 Skill 冲突 · 调查与处置补记

原卡 `CUA-0001` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 证据与状态

原段落标明的日期。

优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

原件 `cua_issues:windows/issues/CUA-0001/issue.md#L48`。

## 证据与状态

原段落标明的日期。

C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0001/issue.md#L51`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。三新进程中完整读取保留根、编辑器和计数标签引用；无身份 File 2 更新为新引用 20，符合已修订 Skill。文档／Skill 检查先前已通过。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0001/issue.md#L53`。

[原记录 · \[Windows\] Windows Skill 仍称完整 App 读取会重新编号，与实际会话稳定引用及共享 …](I_20261017_cua-0001-13c2198b0.md) · [同月目录](INDEX.md)
