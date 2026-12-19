---
topics: ["window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0733_cua-0448-d04-011-menu-ancestor-identifier"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D04-011-menu-ancestor-identifier"]
---

# [macOS] D04-011-menu-ancestor-identifier · 日历的导出菜单和 Fiji 的 Properties 菜单都因父菜单项的 AXIdentifier 变化而在派发前拒绝。日历的同一原生菜单项通过 AXPress 打开了对应的本地导出面板。

任务 `D04-011`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · mechanism_verified_calendar_retest_pending

原台账责任判断 · macOS SDK application-menu ancestry validation

优先级 · P3

范围 · 日历的导出菜单和 Fiji 的 Properties 菜单都因父菜单项的 AXIdentifier 变化而在派发前拒绝。日历的同一原生菜单项通过 AXPress 打开了对应的本地导出面板。候选修复以菜单的原生父子路径验证祖先，保留目标菜单项本身的身份和接收窗口检查。Fiji 候选版一次点击打开实际属性面板。独立 AppKit 保存回归在新旧版本上均后台执行一次。日历同初态仍待候选版复测。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D04-011-menu-ancestor-identifier`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Calendar 和 Fiji 菜单祖先 AXIdentifier 变化使原叶动作被误拒](I_20261208_0733_cua-0448-d04-011-menu-ancestor-identifier.md) · [同月目录](INDEX.md)
