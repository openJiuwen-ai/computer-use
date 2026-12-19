---
topics: ["target-binding", "input-routing", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261207_2108_cua-0385-d01-054-parent-publication"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D01-054-parent-publication"]
---

# [macOS] D01-054-parent-publication · 主窗口树中重复展示的浮层元素现按观察时确认的子窗口派发。原公开点击一次生效。浮层关闭后，同一引用返回 stale_target，实际输入为零。

任务 `D01-054`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_fixed

原台账责任判断 · SDK observation-to-input surface binding

优先级 · P3

原因 · The same retained native button is published within both the owner document tree and the independently verified child interface. The parent copy retains the parent input scope although its native interaction surface is the child.

措施 · The original AXWindow of each observed element may narrow its address to a confirmed child of the captured window. Live attachment and exact element membership remain mandatory.

范围 · 主窗口树中重复展示的浮层元素现按观察时确认的子窗口派发。原公开点击一次生效。浮层关闭后，同一引用返回 stale_target，实际输入为零。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D01-054-parent-publication`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Chrome 主树授权按钮被绑定到父窗口而非确认的权限弹窗](I_20261207_2108_cua-0385-d01-054-parent-publication.md) · [同月目录](INDEX.md)
