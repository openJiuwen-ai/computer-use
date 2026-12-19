---
topics: ["input-routing", "foreground"]
relations:
  follows: ["I_20261017_cua-0002-4d970172d"]
sources: ["cua_issues:windows/issues/CUA-0002/issue.md#L45", "cua_issues:windows/issues/CUA-0002/issue.md#L48", "cua_issues:windows/issues/CUA-0002/issue.md#L50"]
---

# [Windows] 禁用按钮点击被正确拒绝，但错误提示将其归因于桌面模式并建议前台辅助 · 调查与处置补记

原卡 `CUA-0002` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 验收条件与处理历史

原段落标明的日期。

优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

原件 `cua_issues:windows/issues/CUA-0002/issue.md#L45`。

## 验收条件与处理历史

原段落标明的日期。

C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0002/issue.md#L48`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。三新进程的禁用按钮均明确 disabled / effect=none，计数保持 0；正常按钮随后恰好一次回调，editor 与 guard 不变。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0002/issue.md#L50`。

[原记录 · \[Windows\] 禁用按钮点击被正确拒绝，但错误提示将其归因于桌面模式并建议前台辅助](I_20261017_cua-0002-4d970172d.md) · [同月目录](INDEX.md)
