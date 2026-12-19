---
topics: ["target-binding", "input-routing"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261207_2211_cua-0393-d11-011-directed-xml-row"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-011-directed-xml-row"]
---

# [macOS] D11-011-directed-xml-row · Inkscape 定向点击曾折叠目标子行的父行。GTK 收到了正确的点击坐标，但沿用了上一次停留在父行箭头的悬停状态。定向点击现先更新窗口内指针位置，再校验接收者并派发一次点击。

任务 `D11-011`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_fixed

原台账责任判断 · macOS SDK window-directed click

优先级 · P1

原因 · GTK tree selection trusts the cached disclosure hover before resolving the press point. The addressed click omitted window-local pointer positioning.

措施 · Send a window-directed move before the requested click, using the existing preparation, receiver recheck, and paired input sequence.

范围 · Inkscape 定向点击曾折叠目标子行的父行。GTK 收到了正确的点击坐标，但沿用了上一次停留在父行箭头的悬停状态。定向点击现先更新窗口内指针位置，再校验接收者并派发一次点击。GTK 实验与 Inkscape 原浮窗均选中正确子行，系统指针位置保持不变。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-011-directed-xml-row`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Inkscape 定向点击 XML 子行误折叠父行](I_20261207_2211_cua-0393-d11-011-directed-xml-row.md) · [同月目录](INDEX.md)
