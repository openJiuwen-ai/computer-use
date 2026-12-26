---
topics: ["window-observation", "build-runtime", "documentation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261207_2100_cua-0384-d01-054-document-witness"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D01-054-document-witness"]
---

# [macOS] D01-054-document-witness · 权限浮层控件的 AXWindow 属于另一原生窗口。现有修复会从原窗口采样继承的文档证据，并保留可证实的同窗口代理更新。

任务 `D01-054`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · fixed_mechanism

原台账责任判断 · macOS SDK target validation

原因 · The inherited document constraint used the retained leaf's AXWindow as the query object even when that window was a distinct native popup.

措施 · Use a new proxy only with matching window-server ID and application process, or exact AX identity. Otherwise query the original boundary.

效果 · none_before_fix

范围 · 权限浮层控件的 AXWindow 属于另一原生窗口。现有修复会从原窗口采样继承的文档证据，并保留可证实的同窗口代理更新。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D01-054-document-witness`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Chrome 权限弹窗元素误用自身窗口采样父文档证据](I_20261207_2100_cua-0384-d01-054-document-witness.md) · [同月目录](INDEX.md)
