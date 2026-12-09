---
topics: ["window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0500_cua-0436-d15-055-cura-qml-press-no-effect"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D15-055-cura-qml-press-no-effect"]
---

# [macOS] D15-055-cura-qml-press-no-effect · Cura 5.6.0 的「Get started」和「Slice」由 SDK 按元素派发 AXPress 后均无预期变化。

任务 `D15-055`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_open

原台账责任判断 · Independent raw AXPress also succeeded at the macOS API boundary while Cura was in front. It did not start the slicing engine. Directed pointer input started the same loaded job while OpenSCAD remained in front.

优先级 · P3

范围 · Cura 5.6.0 的「Get started」和「Slice」由 SDK 按元素派发 AXPress 后均无预期变化。批量任务中，Cura 已在前台时直接调用系统 AXPress，返回 0 后依旧未切片。将测试 OpenSCAD 窗口置前后，Cura 接受一次同按钮的后台坐标点击，切片完成。选路需要控件动作的实际语义证据。仅在能确认原动作未执行时才尝试下一机制。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D15-055-cura-qml-press-no-effect`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Cura QML Slice 的 AXPress 成功回报没有触发切片](I_20261208_0500_cua-0436-d15-055-cura-qml-press-no-effect.md) · [同月目录](INDEX.md)
