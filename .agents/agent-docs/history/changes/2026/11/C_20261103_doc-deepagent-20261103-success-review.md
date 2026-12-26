---
topics: ["agent-integration"]
relations:
  related: ["I_20261103_cua-0018-scroll-ax-parent-discovery", "I_20261103_cua-0019-popup-two-scope-renderings", "I_20261103_cua-0020-write-read-receipt-ambiguity", "I_20261103_cua-0021-repeat-tree-agent-cost"]
sources: ["cua-docs:deepagent-20261103-success-review.zh-CN.md"]
---

# DeepAgent 成功运行复盘：2026-11-03 14:16–14:18

研发或验收记录。日期 2026-11-03 采用来源文件或批次日期。

Agent 记录：events.jsonl。模型名 deepseek-flash，allow_global_input=true。

SDK／原生记录：日志。下文“原生日志行号”均指此文件。

## 机制与选择

1 · 菜单按钮调用差异：对齐 Inspector 与 SDK 的对象、准备、执行和后续观察，再确认是否需改选路 · 给定元素一次调用打开目标菜单；能区分动作无效与展开后收起／漏读；不依赖应用名称，不在已派发后盲目重放

2 · 不完整父链下的目标显露准备 · 元素离屏、AX 父链跳过滚动容器时，单次 click 内有界滚动到同一目标并点击；错误区域无进展时准确退出

## 验证及边界

用户进一步要求排查后，先完成 SDK／Inspector 对照诊断。该轮真实操作与第 11 节的用户报告分开记录。SDK 动作采集和两个显式动作都已确认可用，普通 click 的多种对照也成功；该轮结束时尚未复现历史第 14 次的失败。

独立窗口采样还确认：菜单确实存在时，后续表单截图可能不包括另一个独立菜单窗口；树中仍有选项。这是观察范围和交付的问题，支持第 5、7 节的改进，但不足以独立解释历史第 14 次连树里也没有菜单的现象。不得把“截图没显示”直接当作“读取把菜单收起”，也不得把本轮成功写成原缺陷已修复。

原件 `cua-docs:deepagent-20261103-success-review.zh-CN.md`。 内容摘要 `de83cf6fb30685cb`。

[相关 · 扁平 AX 父链阻断离屏控件显露](../../../issues/2026/11/I_20261103_cua-0018-scroll-ax-parent-discovery.md) · [相关 · 弹出选择器两套展示造成作用域混用](../../../issues/2026/11/I_20261103_cua-0019-popup-two-scope-renderings.md) · [相关 · 写入已成功、后续读取失败的回执容易诱发重试](../../../issues/2026/11/I_20261103_cua-0020-write-read-receipt-ambiguity.md) · [同月目录](INDEX.md)
