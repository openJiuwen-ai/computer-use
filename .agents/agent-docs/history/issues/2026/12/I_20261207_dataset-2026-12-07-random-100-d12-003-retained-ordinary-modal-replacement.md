---
topics: ["target-binding", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0243_cua-0422-d12-003-retained-ordinary-modal-replacement"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-003-retained-ordinary-modal-replacement"]
---

# [macOS] D12-003-retained-ordinary-modal-replacement · Audacity 的导出方式窗口关闭后，旧 AX 引用已失效，WindowServer 仍保留一个已移出屏幕且无原生父窗口的对象。

任务 `D12-003`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · fixed_verified

原台账责任判断 · macOS retained modal boundary

范围 · Audacity 的导出方式窗口关闭后，旧 AX 引用已失效，WindowServer 仍保留一个已移出屏幕且无原生父窗口的对象。SDK 原先仅对已知 sheet 识别这组关闭证据，导致新导出窗口的定向点击零派发。现在普通模态也可凭原引用失效及原生脱离证据退出阻塞，当前真模态和证据不全的旧窗口仍保留原检查。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-003-retained-ordinary-modal-replacement`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Audacity 旧普通模态关闭后仍阻塞新导出窗口](I_20261208_0243_cua-0422-d12-003-retained-ordinary-modal-replacement.md) · [同月目录](INDEX.md)
