---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-033/attempt-001/control/uncertain-axpress-modal-observation.zh-CN.md"]
---

# [macOS] AXPress 异常后的当前模态窗口

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D16-033 call 5，QGIS Properties · Window 2 的 Element 213 点击返回 AX -25204。写后实际交付 Window 3 的当前模态 Layer Properties - points — Symbology、AX 树及截图。摘要同时列出 Window 4 和 Window 3，catalogue complete · 原生请求 94 确认 AXPress 已调用、PID 8347、dispatch unknown、cleanup complete。派发前目录行 7858 和写后目录行 7908 为同一 session、App、进程化身。

Shotcut Open File，准备 call 3 · Window 5 的 Element 1 点击返回 AX -25204。同次交付 Window 59 为 current、reports input、modal，AX 根为 Open File，Open 按钮 disabled。摘要只列出 Window 59，catalogue partial；该窗图片未交付 · 同次输出已有选择文件的实际控件。公开摘要没有 parent，现有宿主证据未封存对应的原生请求和父边。需用原生日志确认 AXPress、同一 App 化身和 parentState。不能推断已打开文件。工具返回

## 机制与选择

保持现有写后观察和错误流程。当前 related_window_summary 只比较 WindowIdentity 的集合，输出「新观察到的目录条目」及目录覆盖。它故意不证明新窗由动作创建。原有 WriteWithObservation 在 effect possible 时已经运行一次有界观察并把该 Observation 附在原异常上。使用它的目录、已采集 AX 树和窗口覆盖，不增加读取、等待、前台准备或动作。

第一版只丰富不确定的对象点击。用最终原生 step 的 typed 证据确认实际请求为 click、AXPress 在 input 阶段已调用、目标 Binding 精确匹配、dispatch unknown。可从现有完整 NativeImpact 和 StepResult.target 得到这一事实；若 P011 已有受限的输入事实投影，可复用相同证据来源。错误字符串中的 -25204 不参与选路或识别。原生错误、effect possible、派发和清理各自保持原值。

## 验证及边界

D16-033 call 5，QGIS Properties · Window 2 的 Element 213 点击返回 AX -25204。写后实际交付 Window 3 的当前模态 Layer Properties - points — Symbology、AX 树及截图。摘要同时列出 Window 4 和 Window 3，catalogue complete · 原生请求 94 确认 AXPress 已调用、PID 8347、dispatch unknown、cleanup complete。

Shotcut Open File，准备 call 3 · Window 5 的 Element 1 点击返回 AX -25204。同次交付 Window 59 为 current、reports input、modal，AX 根为 Open File，Open 按钮 disabled。摘要只列出 Window 59，catalogue partial；该窗图片未交付 · 同次输出已有选择文件的实际控件。公开摘要没有 parent，现有宿主证据未封存对应的原生请求和父边。需用原生日志确认 AXPress、同一 App 化身和 parentState。不能推断已打开文件。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-033/attempt-001/control/uncertain-axpress-modal-observation.zh-CN.md`。 内容摘要 `40ac2ce42d2530a6`。

[同月目录](INDEX.md)
