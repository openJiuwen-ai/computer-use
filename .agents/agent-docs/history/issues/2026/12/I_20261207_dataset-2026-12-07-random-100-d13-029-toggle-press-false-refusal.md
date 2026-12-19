---
topics: ["target-binding", "input-routing", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261207_2354_cua-0401-d13-029-toggle-press-false-refusal"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D13-029-toggle-press-false-refusal"]
---

# [macOS] D13-029-toggle-press-false-refusal · GitHub Desktop 第二处改动的无障碍复选框尺寸为 1×1。原版普通点击因鼠标命中容器且策略排除 AXPress 而误拒。同一元素的显式 AXPress 成功，实际部分提交仅包含第一处修改。

任务 `D13-029`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_fixed

原台账责任判断 · macOS SDK click offer selection for checkboxes and radios

优先级 · P3

原因 · The checkbox-role policy excluded a live declared AXPress offer from all ordinary clicks. Both native hit queries returned the surrounding container while the actionable AX checkbox had a one-point frame.

措施 · A live primary AXPress on a check/radio control keeps an ordinary-click fallback offer. Eligible primary mouse routes and established tab routes retain priority. Native dispatch still validates the original target.

范围 · GitHub Desktop 第二处改动的无障碍复选框尺寸为 1×1。原版普通点击因鼠标命中容器且策略排除 AXPress 而误拒。同一元素的显式 AXPress 成功，实际部分提交仅包含第一处修改。 修复后一次普通点击在 0.930 秒内派发到原控件，使用 AXPress 且该调用没有前台切换。Git 提交和剩余差异均复验通过。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D13-029-toggle-press-false-refusal`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] GitHub Desktop 的 1×1 差异复选框被普通点击误拒](I_20261207_2354_cua-0401-d13-029-toggle-press-false-refusal.md) · [同月目录](INDEX.md)
