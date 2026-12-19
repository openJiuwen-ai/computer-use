---
topics: ["project-evolution"]
relations:
  related: ["I_20261030_src-campaign-model-01-coordinator-offline-tooling"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-23", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-5"]
---

# [macOS] 批次复盘 · 协调者离线素材/检查工具调用错误

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已确认模型使用错误，两次已纠正；未产生GUI输入或SDK缺陷。

状态依据 · 默认 Python 缺 PIL、seed helper 路径及把 native attempts 当 public operations 的核查错误均纠正，无 GUI 输入/SDK 缺陷。

余项 · 保留检查成本；两次 native 尝试/一次实际输入不能计成两次公共保存。

## 归因审核

类别 · 真实模型误用

现象 · 离线Python/helper参数/操作计数误用

证据结论 · 错误在检查层可定位，纠正后检查完成；不作GUI/SDK失败

当时状态 · 当次纠正

仍待验证 · 不把nativeattempt数当publicoperation数

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-23`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-5`。

[相关 · CAMPAIGN-MODEL-01 协调者离线素材/检查工具调用错误](I_20261030_src-campaign-model-01-coordinator-offline-tooling.md) · [同月目录](INDEX.md)
