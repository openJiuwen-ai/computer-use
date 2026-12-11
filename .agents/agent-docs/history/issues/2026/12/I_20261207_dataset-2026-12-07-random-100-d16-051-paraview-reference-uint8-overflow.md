---
topics: ["verification"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0646_cua-0446-d16-051-paraview-reference-uint8-overflow"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D16-051-paraview-reference-uint8-overflow"]
---

# [macOS] D16-051-paraview-reference-uint8-overflow · ParaView 的参考步骤直接用原始 uint8 数组相乘，实测两个值均溢出为 144。任务操作先转换为 uint32，原验收要求保持不变，独立重读 VTI 核实 16,384 个体素和顺序。

任务 `D16-051`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_dataset_mismatch

原台账责任判断 · dataset reference calculation on unsigned 8-bit fixture data

范围 · ParaView 的参考步骤直接用原始 uint8 数组相乘，实测两个值均溢出为 144。任务操作先转换为 uint32，原验收要求保持不变，独立重读 VTI 核实 16,384 个体素和顺序。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D16-051-paraview-reference-uint8-overflow`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] ParaView 参考表达式在 uint8 上计算平方发生溢出](I_20261208_0646_cua-0446-d16-051-paraview-reference-uint8-overflow.md) · [同月目录](INDEX.md)
