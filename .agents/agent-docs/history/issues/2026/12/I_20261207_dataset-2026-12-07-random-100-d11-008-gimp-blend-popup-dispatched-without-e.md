---
topics: ["action-receipts", "input-routing", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0617_cua-0443-d11-008-gimp-blend-popup-dispatched-without-effect"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-008-gimp-blend-popup-dispatched-without-effect"]
---

# [macOS] D11-008-gimp-blend-popup-dispatched-without-effect · GIMP 2.10.38 的混合模式菜单中，同一 Overlay 项、同一观察像素分别试了定向和显式全局点击。定向回执显示已派发，菜单关闭后仍为 Normal。

任务 `D11-008`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_open

原台账责任判断 · GIMP layer-mode popup directed mouse delivery

范围 · GIMP 2.10.38 的混合模式菜单中，同一 Overlay 项、同一观察像素分别试了定向和显式全局点击。定向回执显示已派发，菜单关闭后仍为 Normal。显式全局点击一次将该图层组改为 Overlay。同类菜单打开有时只聚焦，已聚焦时用定向 Space 可以打开。用例完成后仍保留定向路线缺口。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-008-gimp-blend-popup-dispatched-without-effect`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] GIMP 混合模式菜单定向点击 Overlay 后仍为 Normal](I_20261208_0617_cua-0443-d11-008-gimp-blend-popup-dispatched-without-effect.md) · [同月目录](INDEX.md)
