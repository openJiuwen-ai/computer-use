---
topics: [window-observation, action-receipts]
sources: ["cua_issues:issues/CUA-0415/issue.md", "2026-12-07-macos-random-100/D04-011"]
---

# [macOS] 点击已派发后日期字段仍折叠

12 月 8 日 01:25 可核实的本机记录来自日历任务 D04-011。打开独立测试日程的日期检查器，点击已观察到的日期行，预期展开可编辑字段。AXPress 与定向鼠标都回报已派发，SDK 随后读到的日期区仍然折叠。同一位置的一次显式全局点击可以展开。

该轮证据覆盖输入回执与最终界面。要区分输入未生效和展开后再次收起，还需要在 SDK 回读前独立观察字段。原始批次为 `2026-12-07-macos-random-100`，原问题号为 `CUA-0415`。
