---
topics: ["action-receipts", "window-observation", "performance"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261207_2317_cua-0398-d15-043-save-ax-modal-timeout"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D15-043-save-ax-modal-timeout"]
---

# [macOS] D15-043-save-ax-modal-timeout · OpenSCAD 同一保存操作的 AXPress 在 2.257 秒后返回效果待确认，同时回执已附带打开的 Save File。全新初态下窗口定向 ⌘S 在 0.675 秒内完成派发并打开同类面板。

任务 `D15-043`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_latency_issue

原台账责任判断 · macOS synchronous accessibility action callback while a modal panel is open

原因 · The native AX callback does not return before the messaging timeout, while the original action has already opened the modal save panel. The SDK preserves possible effect and supplies the observed window choice.

范围 · OpenSCAD 同一保存操作的 AXPress 在 2.257 秒后返回效果待确认，同时回执已附带打开的 Save File。全新初态下窗口定向 ⌘S 在 0.675 秒内完成派发并打开同类面板。两条路线均保留各自的真实效果。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D15-043-save-ax-modal-timeout`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] OpenSCAD、FreeCAD、QGIS 与 ParaView 打开文件或选项模态后 AX…](I_20261207_2317_cua-0398-d15-043-save-ax-modal-timeout.md) · [同月目录](INDEX.md)
