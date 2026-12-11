---
topics: ["project-evolution"]
relations:
  related: ["I_20261104_src-diverse-model-04"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-32", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-8"]
---

# [macOS] 批次复盘 · 文字路径探索及数值选择偏差

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待评估。D11-011 模型对文字路径工具栏探索有额外点击：居中对齐使字越过路径起点，撤销；字距输入第一次造成 0.02 而非 2；水平偏移双击选取数值不完整导致 340，Home/Shift-End 全选后改为 40。具体回执及观察见 D11-011 action-extract 与原日志。以上不认定为项目缺陷。最终通过 Inkscape XML Editor 明确设 startOffset=10%，字距 2px。

状态依据 · 居中越过路径起点、首次字距0.02、数值未全选成340，撤销或全选纠正；最终 startOffset=10%、字距2px。

余项 · 最终参数正确不证明首次输入正确；不认定 SDK 缺陷或通用模型能力修复。

## 归因审核

类别 · 真实模型误用

现象 · 文字路径对齐探索、字距及数值选取不完整

证据结论 · 观察到0.02/340等错误状态，重新全选/明确XML设值恢复

当时状态 · 卡状态待评估

仍待验证 · 不以最终产物反推首次输入正确

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-32`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-8`。

[相关 · DIVERSE-MODEL-04](../11/I_20261104_src-diverse-model-04.md) · [同月目录](INDEX.md)
