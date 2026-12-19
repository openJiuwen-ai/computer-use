---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/README.md@worktree-88a8de4d5d59"]
---

# 控制与输入

研发或验收记录。日期 2026-12-09 采用本次登记日，实际事件日期待考。

Microsoft UIA、NVDA、CUA、Peekaboo、Hammerspoon，以及后台输入与滑块拖动等源码和实测对照。

点击、文字输入与写入派发：跨项目逐项对照（2026-10-23）：固定当前 v6、Rust cua-driver、pywinauto、Hammerspoon 与 Peekaboo；核对恢复／激活／key-window／控件焦点／派发／交付／清理，区分已有能力、缺项及待复现风险。详细源码笔记：本项目 Windows／公共 Python、cua-driver 三端、其他开源项目。

## 机制与选择

cua-driver 五项点击机制逐项对照与修复（2026-10-23）：隔离比较后台准备、局部坐标与 PID 通道，检查窗口变化后的实时守卫；修复 AXPress 返回特定错误后的 toggle 稳定值确认，含最小原生正反例与 Finder 任务证据，另列未完成范围。

Windows 讲述人实现调研（2026-10-16）：阅读与输入位置分离、事件等待和权限边界；资料／静态调研，尚未新增生产能力或完成动态验收。

原件 `cua-programmatic-toolkit:docs/research/control/README.md@worktree-88a8de4d5d59`。 内容摘要 `88a8de4d5d59cb80`。

[同月目录](INDEX.md)
