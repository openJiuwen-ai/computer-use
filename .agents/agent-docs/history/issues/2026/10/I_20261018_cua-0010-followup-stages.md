---
topics: ["window-observation", "agent-integration"]
relations:
  follows: ["I_20261017_cua-0010"]
sources: ["cua_issues:windows/issues/CUA-0010/issue.md#L49", "cua_issues:windows/issues/CUA-0010/issue.md#L58"]
---

# [Windows] 语义查询把宿主内的 Window 子内容当作独立窗口跳过，已观察按钮按名称查找失败 · 调查与处置补记

原卡 `CUA-0010` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 状态历史

按原卡更新日编目，段落未给出独立日期。

2026-10-17 测试端：真实应用发现，最小原生场景复现，完成 Codex 实测对照，ready，priority 留优化端。新计算器和自建夹具已关闭，无发送、预约、文件或系统设置变更。

2026-10-18 优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

2026-10-18 C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0010/issue.md#L49`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。三新进程真实 Window 角色 MDI 子窗体均可语义定位并回调；脱离／重建后旧引用和旧 App 查询均拒绝且 count=1，显式新窗口才到 2，原 App 保持原根。C6 计算器三次 UI 重置和相邻查询合同为已有同源证据。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0010/issue.md#L58`。

[原记录 · \[Windows\] 语义查询把宿主内的 Window 子内容当作独立窗口跳过，已观察按钮按名称查找失败](I_20261017_cua-0010.md) · [同月目录](INDEX.md)
