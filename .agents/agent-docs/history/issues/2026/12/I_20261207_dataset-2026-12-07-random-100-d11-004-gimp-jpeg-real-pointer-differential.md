---
topics: ["input-routing"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0846_cua-0454-d11-004-gimp-jpeg-real-pointer-differential"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-004-gimp-jpeg-real-pointer-differential"]
---

# [macOS] D11-004-gimp-jpeg-real-pointer-differential · JPEG 确认窗由独立的 file-jpeg 子进程承载。定向点击的按下和松开到达该进程的正确窗口及按钮中心，真实指针在窗外时弹窗未关闭，输出为空。同一弹窗同一点一次全局点击完成导出。

任务 `D11-004`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_application_effect_differential

原台账责任判断 · WindowServer receiver and file-jpeg application effect

范围 · JPEG 确认窗由独立的 file-jpeg 子进程承载。定向点击的按下和松开到达该进程的正确窗口及按钮中心，真实指针在窗外时弹窗未关闭，输出为空。同一弹窗同一点一次全局点击完成导出。第二个同类弹窗以真实指针位于按钮处复验，定向点击一次完成导出。两次弹窗的实际事件接收者均经 PID 事件监听验证。此证据支持特定控件对真实指针状态的依赖。该对照未定位 GTK 内部消费鼠标事件的检查。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-004-gimp-jpeg-real-pointer-differential`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] GIMP JPEG 确认按钮收到正确按放但物理指针在窗外时无效](I_20261208_0846_cua-0454-d11-004-gimp-jpeg-real-pointer-differential.md) · [同月目录](INDEX.md)
