---
topics: ["target-binding", "input-routing", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261207_2248_cua-0396-d03-065-checkbox-exposed-hit"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D03-065-checkbox-exposed-hit"]
---

# [macOS] D03-065-checkbox-exposed-hit · Zotero 标签复选框的元素点击被误拒，改用窗口内坐标便生效。中心和常规采样点都落在有独立 AXPress 的标签文字上。原控件在文字之外仍有可直接命中的区域。

任务 `D03-065`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_fixed

原台账责任判断 · macOS SDK window-directed element click geometry

优先级 · P3

原因 · The center and fixed inset of a compact control hit a descendant caption that itself declares AXPress. The fixed sampling left the exposed parts of the original control unqueried.

措施 · Use the competing control's frame to generate additional read-only candidates in the exposed area. Require the original live receiver and preserve the same frozen point at dispatch.

范围 · Zotero 标签复选框的元素点击被误拒，改用窗口内坐标便生效。中心和常规采样点都落在有独立 AXPress 的标签文字上。原控件在文字之外仍有可直接命中的区域。 SDK 现根据实际遮挡查找剩余区域，并校验原控件后派发。复选框一次元素点击即筛出四条目标，预置的无关项被隐藏。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D03-065-checkbox-exposed-hit`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Zotero 标签复选框的可点击边缘被采样策略漏掉](I_20261207_2248_cua-0396-d03-065-checkbox-exposed-hit.md) · [同月目录](INDEX.md)
