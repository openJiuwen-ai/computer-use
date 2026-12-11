---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/README.md", "document-revision:2db358336b7736faa47bef79785b67d1b902b5c1"]
---

# 控制与输入

研发或验收记录。日期 2026-10-31 采用Git 提交日期。

Microsoft UIA、NVDA、CUA、Peekaboo、Hammerspoon，以及后台输入与滑块拖动等源码和实测对照。

Computer 全局按键的 constructor metadata 候选（2026-10-31）：保留原生 modifier metadata 并显式组合 held flags；限定 Computer key 分支，真实首次效果仍待独立 B 验证。

## 机制与选择

cua-driver 五项点击机制逐项对照与修复（2026-10-23）：隔离比较后台准备、局部坐标与 PID 通道，检查窗口变化后的实时守卫；修复 AXPress 返回特定错误后的 toggle 稳定值确认，含最小原生正反例与 Finder 任务证据，另列未完成范围。

Windows 讲述人实现调研（2026-10-16）：阅读与输入位置分离、事件等待和权限边界；资料／静态调研，尚未新增生产能力或完成动态验收。

原件 `cua-programmatic-toolkit:docs/research/control/README.md`。 版本 `2db358336b7736faa47bef79785b67d1b902b5c1`。 内容摘要 `036c0a2adc7dfe55`。

[同月目录](INDEX.md)
