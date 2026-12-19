---
topics: ["input-routing", "window-observation", "build-runtime"]
relations:
  follows: ["I_20261017_cua-0007"]
sources: ["cua_issues:windows/issues/CUA-0007/issue.md#L49", "cua_issues:windows/issues/CUA-0007/issue.md#L58"]
---

# [Windows] 无 RuntimeId 关系节点的输入拒绝建议刷新原元素，但原元素读取不能更新其身份 · 调查与处置补记

原卡 `CUA-0007` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 状态历史

按原卡更新日编目，段落未给出独立日期。

2026-10-17 测试端：建立并诊断，ready，优先级留优化端分诊；未改产品实现。记录中的“初次身份不足来源为何随采集阶段变化”不作为已修复或已穷尽的结论。

2026-10-18 优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

2026-10-18 C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0007/issue.md#L49`。

## C6 同会话验收关闭（2026-10-18）

原段落标明的日期。

用户明确授权“你自己验证即可”。产品源码在本批未改变，由本会话依据固定候选及版本清楚的继承证据验收。三新进程均复现无身份旧引用，提示明确要求 App.read；局部读取后旧引用仍拒绝，新引用原生展开 File 菜单，三个实际桌面图均已核验。 详见 验证记录 和 ../../VERIFICATION-20261018-C6.md。整体 GA 仍未通过。

原件 `cua_issues:windows/issues/CUA-0007/issue.md#L58`。

[原记录 · \[Windows\] 无 RuntimeId 关系节点的输入拒绝建议刷新原元素，但原元素读取不能更新其身份](I_20261017_cua-0007.md) · [同月目录](INDEX.md)
