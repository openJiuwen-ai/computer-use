---
topics: ["preview"]
relations:
  follows: ["I_20261017_cua-0006"]
sources: ["cua_issues:windows/issues/CUA-0006/issue.md#L48", "cua_issues:windows/issues/CUA-0006/issue.md#L51", "cua_issues:windows/issues/CUA-0006/issue.md#L53"]
---

# [Windows] RichEdit 的CR分段正文在公共阅读预览中显示为含转义字符的单行 · 调查与处置补记

原卡 `CUA-0006` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 证据、范围与验收

原段落标明的日期。

优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

原件 `cua_issues:windows/issues/CUA-0006/issue.md#L48`。

## 证据、范围与验收

原段落标明的日期。

C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0006/issue.md#L51`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。三次重置读取的 CR 长文按段展示；当前原文四页与夹具的 CR 文本完全一致，共 50701 UTF-16 单位。当前第一轮短文也显示两行且原文 CR 未改。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0006/issue.md#L53`。

[原记录 · \[Windows\] RichEdit 的CR分段正文在公共阅读预览中显示为含转义字符的单行](I_20261017_cua-0006.md) · [同月目录](INDEX.md)
