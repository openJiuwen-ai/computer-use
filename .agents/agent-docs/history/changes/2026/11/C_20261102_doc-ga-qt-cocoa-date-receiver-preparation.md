---
topics: ["target-binding", "input-routing"]
sources: ["cua-docs:ga-qt-cocoa-date-receiver-preparation.zh-CN.md"]
---

# Qt Cocoa 日期输入：接收者准备诊断

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

当时的源码修改仅使恢复路线不再复用窗口快速路径；系统认为进程已经在前台时，实际 activation 能否恢复 Qt 的内容窗口尚无证据。后文匹配构建已证明这项尝试无收益，代码已经撤回；该段仅保留当时的假设与验收目标，不作为当前实现说明。

若仍失败，应保留新的 activation 及窗口/接收者证据，继续确定窗口激活或 provider 语义；不得改测试预期、要求模型手工点击日期框，或擅自开启 global input 来掩盖缺陷。

## 机制与选择

ForegroundAssist.prepare 原有快速返回把“NSWorkspace 前台 PID 匹配＋AXFocusedWindow 匹配”当作可以复用的窗口上下文。本例这两个事实始终成立，因此两次已获准的 foreground recovery 都没有调用实际 activation，只再次设置元素 AXFocused。

Qt 6.8 Cocoa 的 AXFocused setter 调用 QAccessibleActionInterface::setFocusAction()；QAccessibleWidget::doAction 对非 window 控件只调用 QWidget::setFocus()，不会调用 activateWindow()。Qt 的窗口尚未激活时，设置元素焦点不等于它已成为实际输入接收者。因此此例是已有窗口事实不足以恢复原元素接收者，而非应放宽元素焦点验证。

## 验证及边界

新增两种独立机制诊断，由 root 在匹配新 driver 后执行：

只读 Swift helper 为 tests/fixtures/qt_cocoa_date_ax_probe.swift，已编译到 .artifacts/qt-cocoa-date-ax-probe。它限定新建 fixture 的 PID、唯一窗口标题和原日期 AXIncrementor，有界查询 AXNumberOfCharacters、numeric selection 可写性、AXBoundsForRange 的全文／首字及 AXStringForRange，每次 native query 保留 status。

原件 `cua-docs:ga-qt-cocoa-date-receiver-preparation.zh-CN.md`。 内容摘要 `075cbcc5509243f9`。

[同月目录](INDEX.md)
