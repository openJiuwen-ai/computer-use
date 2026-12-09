---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0013"]
sources: ["cua_issues:windows/issues/CUA-0013/issue.md#L39", "cua_issues:windows/issues/CUA-0013/issue.md#L41"]
---

# [Windows] 匿名布局仅声明 ScrollIntoView 时被当作交互边界，后续语义路径找不到已显示按钮 · 调查与处置补记

原卡 `CUA-0013` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 优先级与验收

原段落标明的日期。

C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0013/issue.md#L39`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。C6 源码与驱动仍匹配，既有三新进程最小原生、具名／Invoke 负例、计算器三次 UI 重置、21 项查询及全量回归证据复核有效。Codex 原生对照能力仍未暴露，未标成对照通过。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0013/issue.md#L41`。

[原记录 · \[Windows\] 匿名布局仅声明 ScrollIntoView 时被当作交互边界，后续语义路径找不到已显示…](I_20261018_cua-0013.md) · [同月目录](INDEX.md)
