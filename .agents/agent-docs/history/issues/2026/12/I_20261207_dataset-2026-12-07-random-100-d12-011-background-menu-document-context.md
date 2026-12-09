---
topics: ["target-binding", "input-routing", "foreground", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261108_1504_cua-0430-d12-011-background-menu-document-context"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-011-background-menu-document-context"]
---

# [macOS] D12-011-background-menu-document-context · REAPER 后台窗口有 126 个直接 AX 子项，旧版在接收者已确认时仍强制解析文档，超过 64 项上限后零派发。候选版保留已确认的接收者，原设置和操作列表各一次后台点击打开，前台不变。

任务 `D12-011`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_fixed

原台账责任判断 · macOS background application menu preparation

优先级 · P3

原因 · Background state forced document selection with an already confirmed receiver. The REAPER document exceeding the 64-child discovery cap prevented AXPress.

范围 · REAPER 后台窗口有 126 个直接 AX 子项，旧版在接收者已确认时仍强制解析文档，超过 64 项上限后零派发。候选版保留已确认的接收者，原设置和操作列表各一次后台点击打开，前台不变。同机制的 AppKit 独立回归在旧版零保存，在候选版只保存一次。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-011-background-menu-document-context`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] REAPER 已确认菜单接收者仍被文档枚举上限拒绝](../11/I_20261108_1504_cua-0430-d12-011-background-menu-document-context.md) · [同月目录](INDEX.md)
