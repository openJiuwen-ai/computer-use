---
topics: ["project-evolution"]
relations:
  related: ["I_20261028_src-calib-model-02-finder-sdk-call"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-8", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-2"]
---

# [macOS] 批次复盘 · Finder 执行中的模型调用错误

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已确认模型误用，调用已纠正并保留误用样本。归属：模型工具使用。关联任务：D02-001。

状态依据 · 不存在 API、协程/参数/按键误用及无依据减半截图坐标有直接证据；D08-071 ShiftCmdS 也选错命令。

余项 · 部分报错前同次 click 已派发，不能将整次 isError 说成无效果；正确寻址后的问题分卡。Backspace 历史限制后来由 MEDIA-API-01 增加别名，不扩写为永久模型缺陷。

## 归因审核

类别 · 真实模型误用

现象 · 不存在API、协程未await、错误参数/按键及截图坐标减半等

证据结论 · 文档与实际错误证据支持调用误用；部分语句报错前已有动作，不能一概称整个public call未派发

当时状态 · 当次纠正，历史样本保留

仍待验证 · 正确参数后的几何/编辑器缺陷不自动归模型

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-8`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-2`。

[相关 · CALIB-MODEL-02 Finder 执行中的模型调用错误](I_20261028_src-calib-model-02-finder-sdk-call.md) · [同月目录](INDEX.md)
