---
topics: ["foreground", "window-observation", "performance"]
relations:
  follows: ["I_20261017_cua-0008"]
sources: ["cua_issues:windows/issues/CUA-0008/issue.md#L42", "cua_issues:windows/issues/CUA-0008/issue.md#L51"]
---

# [Windows] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树 · 调查与处置补记

原卡 `CUA-0008` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 状态历史

按原卡更新日编目，段落未给出独立日期。

2026-10-17 测试端：诊断确认预算冲突，ready；未修改产品。夹具界面操作失败后仅停止两个自建进程作为测试清理，不计作工具恢复成功。

2026-10-18 优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

2026-10-18 C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0008/issue.md#L42`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。自然 GameInput 拒绝条件下，三个新执行环境分别约 4.391、4.625、4.594 秒返回结构、截断与未知；长文原文完整。之前真正阻塞 provider 的回收与恢复回归保留为其原候选证据。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0008/issue.md#L51`。

[原记录 · \[Windows\] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树](I_20261017_cua-0008.md) · [同月目录](INDEX.md)
