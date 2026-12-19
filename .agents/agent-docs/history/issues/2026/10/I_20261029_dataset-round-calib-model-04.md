---
topics: ["project-evolution"]
relations:
  related: ["I_20261209_src-calib-model-04-chart-observation"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-10", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-14"]
---

# [macOS] 批次复盘 · 图表操作中的模型寻址错误

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待归因。D07-021 初次错误坐标双击未打开标题，之后对无文本编辑语义的标题节点 typeText 被拒（无派发），观察新截图后正确双击标题并输入；旧坐标轴引用过期被拒（无派发），重读后选用新引用；同次调用 read(image) 后立即坐标点击被拒（图像尚未交付模型，无派发），下一调用依据已交付截图点击。日志 runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-59060.jsonl。

状态依据 · 混合标题坐标错误、非文本节点输入、旧引用与图片未交付门控；多项拒绝无派发。MODEL 前缀不证明全部后效归模型。

余项 · 正确寻址后的图表/元素问题独立判断；本卡无统一根因或关闭证据。

## 归因审核

类别 · 待归因

现象 · 图表标题/旧引用/未交付图像操作混合问题

证据结论 · 错误坐标与过期引用/图像门控有具体事实；正确寻址后另有未知

当时状态 · 原卡待归因

仍待验证 · 模型命名不等于所有后效已归模型

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-10`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-14`。

[相关 · CALIB-MODEL-04 图表操作中的模型寻址错误](../12/I_20261209_src-calib-model-04-chart-observation.md) · [同月目录](INDEX.md)
